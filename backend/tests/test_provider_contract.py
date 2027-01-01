import asyncio
from unittest import IsolatedAsyncioTestCase

from backend.app.provider_contract import Fixture, Route, SyntheticProvider


class Contracts(IsolatedAsyncioTestCase):
    async def test_routes(self):
        for route in Route:
            with self.subTest(route=route):
                provider = SyntheticProvider(route)
                other = SyntheticProvider(route)
                self.assertRaises(PermissionError, provider.consent, Fixture.MATCH, approved=False)
                grant = provider.consent(Fixture.MATCH, approved=True)
                with self.assertRaises(PermissionError):
                    await other.verify(grant)
                proof = await provider.verify(grant)
                self.assertEqual(proof.route, route)
                self.assertEqual(proof.source, "synthetic-contract-only")
                self.assertTrue(provider.valid(proof))
                self.assertFalse(other.valid(proof))
                provider.revoke(grant)
                self.assertFalse(provider.valid(proof))
                negative = await provider.verify(provider.consent(Fixture.MISMATCH, approved=True))
                self.assertFalse(negative.matched)
                self.assertFalse(provider.valid(negative))
                self.assertNotIn(str(grant), str(provider.events))

    async def test_retries(self):
        for fixture in (Fixture.TIMEOUT, Fixture.UNAVAILABLE, Fixture.RETRY_ONCE):
            provider = SyntheticProvider(Route.OTHER)
            grant = provider.consent(fixture, approved=True)
            if fixture == Fixture.RETRY_ONCE:
                self.assertTrue((await provider.verify(grant)).matched)
            else:
                with self.assertRaises((TimeoutError, ConnectionError)):
                    await provider.verify(grant)
            self.assertEqual(provider.events.count("retry"), 1)
            with self.assertRaises(PermissionError):
                await provider.verify(grant)

    async def test_deadline_and_races(self):
        now = 0
        provider = SyntheticProvider(Route.OTHER, clock=lambda: now)
        grant = provider.consent(Fixture.MATCH, approved=True)
        expired = provider.consent(Fixture.MATCH, approved=True)
        results = await asyncio.gather(provider.verify(grant), provider.verify(grant), return_exceptions=True)
        self.assertEqual(sum(isinstance(r, PermissionError) for r in results), 1)
        proof = next(r for r in results if not isinstance(r, BaseException))
        now = 60
        self.assertFalse(provider.valid(proof))
        with self.assertRaises(PermissionError):
            await provider.verify(expired)
        key = provider.consent(Fixture.MATCH, approved=True)
        pending = asyncio.create_task(provider.verify(key))
        await asyncio.sleep(0)
        provider.revoke(key)
        with self.assertRaises(PermissionError):
            await pending
