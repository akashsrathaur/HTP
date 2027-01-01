import asyncio
from dataclasses import replace
from unittest import IsolatedAsyncioTestCase
from unittest.mock import Mock, patch

from backend.app import synthetic_adapters as a
from backend.app.provider_contract import Provider, Route, SyntheticProvider
from backend.app.synthetic_adapters import Fault, Purpose

CASES = {
    Route.AADHAAR: (Purpose.IDENTITY_MATCH, a.Identity(True, True), a.Identity(True, False)),
    Route.DIGILOCKER: (Purpose.ISSUED_DOCUMENT, a.Document(True, False), a.Document(True, True)),
    Route.PAN: (Purpose.TAX_STATUS, a.Tax(True, True), a.Tax(False, True)),
    Route.LICENCE: (Purpose.DRIVING_PRIVILEGE, a.Licence(True, False), a.Licence(True, True)),
    Route.KYC: (Purpose.CUSTOMER_REVIEW, a.Customer(True, False), a.Customer(True, True)),
    Route.CKYCR: (Purpose.REGISTRY_CONFIRMATION, a.Registry(True, True), a.Registry(False, True)),
    Route.OTHER: (Purpose.MEMBERSHIP, a.Membership(True, False), a.Membership(True, True)),
}


class AdapterContracts(IsolatedAsyncioTestCase):
    async def test_auth_scope_and_provenance(self):
        self.assertEqual(set(CASES), set(Route))
        for route, (purpose, yes, no) in CASES.items():
            with self.subTest(route=route):
                box = a.Sandbox(route)
                client: Provider = a.Client(box, box.provision())
                self.assertRaises(PermissionError, box.provision)
                wrong = Route.OTHER if route != Route.OTHER else Route.KYC
                other = a.Sandbox(wrong)
                outsider = a.Client(box, other.provision())
                self.assertRaises(PermissionError, box.consent, purpose, yes, approved=False)
                self.assertRaises(PermissionError, box.consent, CASES[wrong][0], yes, approved=True)
                self.assertRaises(TypeError, box.consent, purpose, CASES[wrong][1], approved=True)
                grant = box.consent(purpose, yes, approved=True)
                self.assertRaises(PermissionError, outsider.revoke, grant)
                with self.assertRaises(PermissionError):
                    await outsider.verify(grant)
                proof = await client.verify(grant)
                self.assertTrue(client.valid(proof))
                self.assertFalse(client.valid(replace(proof, source="other")))
                self.assertFalse(client.valid(replace(proof, route=wrong)))
                self.assertFalse(client.valid(replace(proof, expires=proof.expires + 1)))
                self.assertRaises(PermissionError, outsider.valid, proof)
                client.revoke(grant)
                self.assertFalse(client.valid(proof))
                self.assertNotIn(str(grant), str(box.audit))
                self.assertNotIn(str(proof.reference), str(box.audit))
                self.assertIn("unauthorized", box.audit)
                self.assertIn("revoked", box.audit)

    async def test_fault_matrix(self):
        for route, (purpose, yes, no) in CASES.items():
            with self.subTest(route=route):
                box = a.Sandbox(route)
                client = a.Client(box, box.provision())
                for record, expected in ((yes, True), (no, False)):
                    for fault in (Fault.NORMAL, Fault.TEMPORARY):
                        result = await client.verify(box.consent(purpose, record, approved=True, fault=fault))
                        self.assertIs(result.matched, expected)
                        self.assertIs(client.valid(result), expected)
                for fault, error in ((Fault.OFFLINE, ConnectionError), (Fault.SLOW, TimeoutError)):
                    grant = box.consent(purpose, yes, approved=True, fault=fault)
                    with self.assertRaises(error):
                        await client.verify(grant)
                    with self.assertRaises(PermissionError):
                        await client.verify(grant)
                self.assertEqual(box.audit.count("retry"), 4)
                self.assertEqual(box.audit.count("unavailable"), 2)
                with (
                    patch.object(SyntheticProvider, "_read", return_value="invalid"),
                    self.assertRaises(ValueError),
                ):
                    await client.verify(box.consent(purpose, yes, approved=True))
                self.assertEqual(box.audit[-1], "invalid_response")

    async def test_lifecycle(self):
        for route, (purpose, yes, _) in CASES.items():
            with self.subTest(route=route):
                clock = Mock(return_value=0)
                box = a.Sandbox(route, clock=clock)
                client = a.Client(box, box.provision())
                grant = box.consent(purpose, yes, approved=True)
                pair = await asyncio.gather(
                    client.verify(grant), client.verify(grant), return_exceptions=True
                )
                self.assertEqual(sum(isinstance(r, PermissionError) for r in pair), 1)
                proof = next(r for r in pair if not isinstance(r, BaseException))
                stale = box.consent(purpose, yes, approved=True)
                clock.return_value = 60
                self.assertFalse(client.valid(proof))
                with self.assertRaises(PermissionError):
                    await client.verify(stale)
                for disable in (False, True):
                    pending = box.consent(purpose, yes, approved=True)
                    task = asyncio.create_task(client.verify(pending))
                    await asyncio.sleep(0)
                    if disable:
                        box.disable()
                    else:
                        client.revoke(pending)
                    with self.assertRaises(PermissionError):
                        await task
                new = a.Client(box, box.provision())
                grant = box.consent(purpose, yes, approved=True)
                with self.assertRaises(PermissionError):
                    await client.verify(grant)
                self.assertTrue(new.valid(await new.verify(grant)))

    async def test_preview_and_registry_boundary(self):
        box = a.Sandbox(Route.CKYCR)
        client = a.Client(box, box.provision())
        self.assertRaises(
            PermissionError,
            box.consent,
            Purpose.REGISTRY_CONFIRMATION,
            a.Registry(True, False),
            approved=True,
        )
        grant = box.consent(Purpose.REGISTRY_CONFIRMATION, a.Registry(True, True), approved=True)
        with patch.dict("os.environ", HTP_ENV="production"):
            for route in Route:
                self.assertRaises(RuntimeError, a.Sandbox, route)
            with self.assertRaises(RuntimeError):
                await client.verify(grant)
