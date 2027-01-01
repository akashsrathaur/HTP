"""Internal fixture policies only. No external protocol, I/O or personal data."""

from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum, auto
from time import monotonic
from typing import Protocol
from uuid import UUID

from backend.app.config import validate_environment
from backend.app.provider_contract import Evidence, Fixture, Route, SyntheticProvider


class Purpose(Enum):
    IDENTITY_MATCH = auto()
    ISSUED_DOCUMENT = auto()
    TAX_STATUS = auto()
    DRIVING_PRIVILEGE = auto()
    CUSTOMER_REVIEW = auto()
    REGISTRY_CONFIRMATION = auto()
    MEMBERSHIP = auto()


class Fault(Enum):
    NORMAL = auto()
    TEMPORARY = auto()
    OFFLINE = auto()
    SLOW = auto()


@dataclass(frozen=True)
class Identity:
    matches: bool
    enabled: bool


@dataclass(frozen=True)
class Document:
    issued: bool
    withdrawn: bool


@dataclass(frozen=True)
class Tax:
    active: bool
    matched: bool


@dataclass(frozen=True)
class Licence:
    current: bool
    suspended: bool


@dataclass(frozen=True)
class Customer:
    checked: bool
    review_required: bool


@dataclass(frozen=True)
class Registry:
    found: bool
    eligible_partner: bool


@dataclass(frozen=True)
class Membership:
    enrolled: bool
    cancelled: bool


class Policy(Protocol):
    route: Route
    purpose: Purpose

    def evaluate(self, record: object) -> bool: ...


class Aadhaar:
    route = Route.AADHAAR
    purpose = Purpose.IDENTITY_MATCH

    def evaluate(self, record: object) -> bool:
        if type(record) is not Identity:
            raise TypeError
        return record.matches and record.enabled


class DigiLocker:
    route = Route.DIGILOCKER
    purpose = Purpose.ISSUED_DOCUMENT

    def evaluate(self, record: object) -> bool:
        if type(record) is not Document:
            raise TypeError
        return record.issued and not record.withdrawn


class Pan:
    route = Route.PAN
    purpose = Purpose.TAX_STATUS

    def evaluate(self, record: object) -> bool:
        if type(record) is not Tax:
            raise TypeError
        return record.active and record.matched


class DrivingLicence:
    route = Route.LICENCE
    purpose = Purpose.DRIVING_PRIVILEGE

    def evaluate(self, record: object) -> bool:
        if type(record) is not Licence:
            raise TypeError
        return record.current and not record.suspended


class Kyc:
    route = Route.KYC
    purpose = Purpose.CUSTOMER_REVIEW

    def evaluate(self, record: object) -> bool:
        if type(record) is not Customer:
            raise TypeError
        return record.checked and not record.review_required


class Ckycr:
    route = Route.CKYCR
    purpose = Purpose.REGISTRY_CONFIRMATION

    def evaluate(self, record: object) -> bool:
        if type(record) is not Registry:
            raise TypeError
        if not record.eligible_partner:
            raise PermissionError
        return record.found


class OtherIssuer:
    route = Route.OTHER
    purpose = Purpose.MEMBERSHIP

    def evaluate(self, record: object) -> bool:
        if type(record) is not Membership:
            raise TypeError
        return record.enrolled and not record.cancelled


_POLICIES: dict[Route, type[Policy]] = {
    p.route: p for p in (Aadhaar, DigiLocker, Pan, DrivingLicence, Kyc, Ckycr, OtherIssuer)
}


class ClientKey:
    """An opaque, process-local capability held by the trusted test runner."""


class Sandbox:
    def __init__(self, route: Route, *, clock: Callable[[], float] = monotonic):
        validate_environment()
        self._policy = _POLICIES[route]()
        self._provider = SyntheticProvider(route, clock=clock)
        self._key: ClientKey | None = None

    @property
    def audit(self) -> tuple[str, ...]:
        return tuple(self._provider.events)

    def provision(self) -> ClientKey:
        validate_environment()
        if self._key is not None:
            raise PermissionError
        self._key = ClientKey()
        self._provider.events.append("provisioned")
        return self._key

    def _authorize(self, key: ClientKey) -> None:
        validate_environment()
        if self._key is None or key is not self._key:
            self._provider.events.append("unauthorized")
            raise PermissionError

    def disable(self) -> None:
        self._key = None
        self._provider.clear()

    def consent(
        self, purpose: Purpose, record: object, *, approved: bool, fault: Fault = Fault.NORMAL
    ) -> UUID:
        """Trusted test runner simulates consent. Never callable via an HTTP route."""
        validate_environment()
        try:
            if self._key is None or approved is not True or purpose is not self._policy.purpose:
                raise PermissionError
            if (
                not isinstance(record, (Identity, Document, Tax, Licence, Customer, Registry, Membership))
                or any(type(v) is not bool for v in vars(record).values())
                or not isinstance(fault, Fault)
            ):
                raise TypeError
            matched = self._policy.evaluate(record)
        except (TypeError, PermissionError):
            self._provider.events.append("denied")
            raise
        outcome = Fixture.MATCH if matched else Fixture.MISMATCH
        if fault is Fault.TEMPORARY:
            outcome = Fixture.RETRY_ONCE if matched else Fixture.RETRY_MISMATCH
        elif fault is Fault.OFFLINE:
            outcome = Fixture.UNAVAILABLE
        elif fault is Fault.SLOW:
            outcome = Fixture.TIMEOUT
        return self._provider.consent(outcome, approved=True)

    async def verify(self, key: ClientKey, grant: UUID) -> Evidence:
        self._authorize(key)
        result = await self._provider.verify(grant)
        self._authorize(key)
        return result

    def valid(self, key: ClientKey, evidence: Evidence) -> bool:
        self._authorize(key)
        return self._provider.valid(evidence)

    def revoke(self, key: ClientKey, grant: UUID) -> None:
        self._authorize(key)
        self._provider.revoke(grant)


class Client:
    """Restricted Provider implementation for consumers of the offline contract."""

    def __init__(self, sandbox: Sandbox, key: ClientKey):
        self._sandbox = sandbox
        self._key = key

    async def verify(self, grant: UUID) -> Evidence:
        return await self._sandbox.verify(self._key, grant)

    def valid(self, evidence: Evidence) -> bool:
        return self._sandbox.valid(self._key, evidence)

    def revoke(self, grant: UUID) -> None:
        self._sandbox.revoke(self._key, grant)
