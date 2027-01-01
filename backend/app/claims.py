"""Fixed synthetic issuer attestations. No live identity or regulated source."""

import hashlib
import json
from datetime import timedelta

from sqlalchemy import func, insert, select

from backend.app.passkeys import Denied
from backend.app.schema import issuer_fixtures, organizations, released

RESULT_TTL = timedelta(minutes=5)
RECEIPT_TTL = timedelta(hours=24)
DEFAULT = "synthetic_credential_valid"
PURPOSES = {
    DEFAULT: "demo_entry",
    "age_over_18": "adult_entry",
    "identity_verified": "identity_check",
    "verified_name": "badge_print",
    "verified_address": "sample_delivery",
    "regulated_clearance": "sandbox_review",
}
PROFILES = {
    "cedar": ("Cedar Hall", "venue", (DEFAULT, "age_over_18", "verified_name")),
    "parcel": ("Maple Parcel", "delivery", ("verified_address", "identity_verified")),
    "review": ("Indigo Review Lab", "compliance", ("regulated_clearance",)),
}
# Explicit threshold attestations only. Never derive an age from a document or identifier.
FIXTURES: dict[str, dict[str, bool | str]] = {
    "demo-adult-v1": {
        "age_over_18": True,
        "identity_verified": True,
        "verified_name": "Sample Person A",
        "verified_address": "Unit 1, Fictional Lane",
        "regulated_clearance": True,
    },
    "demo-minor-v1": {"age_over_18": False, "identity_verified": True, "verified_name": "Sample Person B"},
    "demo-basic-v1": {"identity_verified": True},
}


def policy(purpose, claim):
    if claim not in PURPOSES or PURPOSES[claim] != purpose:
        raise Denied


def profile(tx, org):
    code = tx.scalar(
        select(organizations.c.profile_code)
        .where(organizations.c.id == org, organizations.c.status == "approved")
        .with_for_update(read=True)
    )
    if code not in PROFILES:
        raise Denied
    return code


def describe(code, claim):
    if code not in PROFILES or claim not in PROFILES[code][2]:
        raise Denied
    name, category, _ = PROFILES[code]
    return {"name": name, "category": category, "requested": claim, "purpose": PURPOSES[claim]}


def evidence(tx, owner, card, claim):
    row = tx.execute(
        select(issuer_fixtures)
        .where(
            issuer_fixtures.c.user_id == owner,
            issuer_fixtures.c.credential_id == card,
            issuer_fixtures.c.approved,
        )
        .with_for_update(read=True)
    ).first()
    if not row:
        raise Denied
    if claim == DEFAULT:
        value: bool | str = True
    else:
        source = FIXTURES.get(row.evidence_code, {})
        if claim not in source or row.kind != "passport":
            raise Denied
        value = source[claim]
    stamp = hashlib.sha256(json.dumps([str(row.id), row.evidence_code, claim, value]).encode()).digest()
    return value, stamp


def validate(tx, request):
    policy(request.purpose, request.claim)
    if profile(tx, request.organization_id) != request.profile_code:
        raise Denied
    describe(request.profile_code, request.claim)
    value, stamp = evidence(tx, request.user_id, request.credential_id, request.claim)
    if stamp != request.evidence_digest:
        raise Denied
    return value


def release(tx, request):
    value = validate(tx, request)
    tx.execute(
        insert(released).values(
            organization_id=request.organization_id,
            request_id=request.id,
            value=json.dumps(value),
            expires_at=func.clock_timestamp() + RESULT_TTL,
        )
    )
