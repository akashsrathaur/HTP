"""Offline HTP contract. No network, government protocol or wallet issuance."""

import asyncio
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum, auto
from time import monotonic
from typing import Protocol
from uuid import UUID, uuid4

from backend.app.config import validate_environment


class Route(Enum):
    AADHAAR = auto()
    DIGILOCKER = auto()
    PAN = auto()
    LICENCE = auto()
    KYC = auto()
    CKYCR = auto()
    OTHER = auto()


class Fixture(Enum):
    MATCH = auto()
    MISMATCH = auto()
    UNAVAILABLE = auto()
    RETRY_ONCE = auto()
    RETRY_MISMATCH = auto()
    TIMEOUT = auto()


@dataclass(frozen=True)
class Evidence:
    route: Route
    matched: bool
    reference: UUID
    expires: float
    source: str = "synthetic-contract-only"


class Provider(Protocol):
    async def verify(self, grant: UUID) -> Evidence: ...
    def revoke(self, grant: UUID) -> None: ...
    def valid(self, evidence: Evidence) -> bool: ...


class SyntheticProvider:
    """One instance per fixture route, one process and event loop per test."""

    def __init__(self, route: Route, *, clock: Callable[[], float] = monotonic):
        validate_environment()
        if not isinstance(route, Route):
            raise TypeError("Unknown fixture route")
        self.route = route
        self.clock = clock
        self.events: list[str] = []
        self._pending: dict[UUID, tuple[Fixture, float]] = {}
        self._active: dict[UUID, Evidence] = {}
        self._inflight: set[UUID] = set()

    def consent(self, fixture: Fixture, *, approved: bool) -> UUID:
        validate_environment()
        self._prune()
        if approved is not True or not isinstance(fixture, Fixture):
            self.events.append("denied")
            raise PermissionError
        grant = uuid4()
        self._pending[grant] = (fixture, self.clock() + 60)
        self.events.append("consented")
        return grant

    async def _read(self, fixture: Fixture, attempt: int) -> bool:
        await asyncio.sleep(0)
        if fixture is Fixture.TIMEOUT:
            await asyncio.sleep(1)
        if fixture is Fixture.UNAVAILABLE or (
            fixture in (Fixture.RETRY_ONCE, Fixture.RETRY_MISMATCH) and attempt == 0
        ):
            raise ConnectionError
        return fixture in (Fixture.MATCH, Fixture.RETRY_ONCE)

    async def verify(self, grant: UUID) -> Evidence:
        validate_environment()
        item = self._pending.pop(grant, None)
        if item is None or self.clock() >= item[1]:
            self.events.append("denied")
            raise PermissionError
        fixture, deadline = item
        self._inflight.add(grant)
        try:
            for attempt in range(2):
                try:
                    result = await asyncio.wait_for(self._read(fixture, attempt), timeout=0.05)
                except (ConnectionError, TimeoutError):
                    if not attempt and grant in self._inflight and self.clock() < deadline:
                        self.events.append("retry")
                        continue
                    self.events.append("unavailable")
                    raise
                if grant not in self._inflight or self.clock() >= deadline:
                    self.events.append("denied")
                    raise PermissionError
                validate_environment()
                if type(result) is not bool:
                    self.events.append("invalid_response")
                    raise ValueError("Invalid fixture response")
                evidence = Evidence(self.route, result, uuid4(), deadline)
                self.events.append("matched" if result else "mismatch")
                if result:
                    self._active[grant] = evidence
                return evidence
            raise RuntimeError("Attempt limit")
        finally:
            self._inflight.discard(grant)

    def revoke(self, grant: UUID) -> None:
        self._pending.pop(grant, None)
        self._inflight.discard(grant)
        self._active.pop(grant, None)
        self.events.append("revoked")

    def valid(self, evidence: Evidence) -> bool:
        validate_environment()
        self._prune()
        return type(evidence) is Evidence and evidence.matched is True and evidence in self._active.values()

    def _prune(self) -> None:
        now = self.clock()
        self._pending = {k: v for k, v in self._pending.items() if v[1] > now}
        self._active = {k: v for k, v in self._active.items() if v.expires > now}

    def clear(self) -> None:
        self._pending.clear()
        self._active.clear()
        self._inflight.clear()
        self.events.append("disabled")
