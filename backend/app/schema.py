"""Relational boundaries for synthetic development. No document values or bearer secrets."""

import uuid

from sqlalchemy import (
    BigInteger,
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    LargeBinary,
    MetaData,
    String,
    Table,
    Uuid,
    func,
    text,
)
from sqlalchemy import CheckConstraint as Check
from sqlalchemy import ForeignKeyConstraint as Composite
from sqlalchemy import UniqueConstraint as Unique

metadata = MetaData(
    naming_convention={
        "pk": "pk_%(table_name)s",
        "fk": "fk_%(table_name)s_%(column_0_N_name)s",
        "uq": "uq_%(table_name)s_%(column_0_N_name)s",
        "ix": "ix_%(table_name)s_%(column_0_N_name)s",
        "ck": "ck_%(table_name)s_%(constraint_name)s",
    }
)


def table(name: str, *parts: Column | Check | Unique | Composite) -> Table:
    return Table(
        name,
        metadata,
        Column("id", Uuid, primary_key=True, default=uuid.uuid4),
        Column("created_at", DateTime(timezone=True), server_default=func.now(), nullable=False),
        *parts,
    )


def ref(name: str, target: str) -> Column:
    return Column(name, Uuid, ForeignKey(target + ".id"), index=True, nullable=False)


def field(name: str, length: int = 48) -> Column:
    return Column(name, String(length), nullable=False)


def timestamp(name: str) -> Column:
    return Column(name, DateTime(timezone=True), nullable=False)


def expiry() -> Check:
    return Check("expires_at > created_at", name="positive_lifetime")


def user() -> Column:
    return ref("user_id", "users")


def tenant() -> Column:
    return ref("organization_id", "organizations")


users = table(
    "users", field("status"), Check("status IN ('pending','active','suspended','closed')", name="status")
)
profiles = table(
    "user_profiles",
    user(),
    Unique("user_id"),
    field("locale", 5),
    Check("locale IN ('en','hi')", name="locale"),
)
devices = table(
    "devices",
    user(),
    Unique("id", "user_id"),
    Column("risk_ticket", Uuid, unique=True),
    Column("trusted", Boolean, nullable=False, server_default=text("false")),
    Column("revoked_at", DateTime(timezone=True)),
)
for name in ("sessions", "authenticators"):
    table(
        name,
        user(),
        Column("device_id", Uuid, nullable=False),
        Composite(["device_id", "user_id"], ["devices.id", "devices.user_id"]),
        timestamp("expires_at"),
        expiry(),
        Column("revoked_at", DateTime(timezone=True)),
    )
organizations = table(
    "organizations",
    field("status"),
    Check("status IN ('pending','approved','suspended','closed')", name="status"),
)
roles = table(
    "roles", tenant(), field("code"), Unique("organization_id", "code"), Unique("organization_id", "id")
)
permissions = table("permissions", field("code"), Unique("code"))
table(
    "role_permissions",
    ref("role_id", "roles"),
    ref("permission_id", "permissions"),
    Unique("role_id", "permission_id"),
)
members = table(
    "organization_members",
    tenant(),
    user(),
    Column("role_id", Uuid, nullable=False),
    Composite(["organization_id", "role_id"], ["roles.organization_id", "roles.id"]),
    Unique("organization_id", "user_id"),
    Unique("organization_id", "id"),
    Column("active", Boolean, nullable=False, server_default=text("false")),
)
providers = table(
    "provider_integrations",
    field("code"),
    Unique("code"),
    field("environment"),
    Check("environment='synthetic'", name="synthetic_only"),
)
credentials = table(
    "identity_credentials",
    user(),
    ref("provider_id", "provider_integrations"),
    field("kind"),
    field("status"),
    Check(
        "status IN ('unverified','pending','verified','expired','revoked','suspended','failed')",
        name="status",
    ),
    timestamp("expires_at"),
    expiry(),
    Unique("user_id", "id"),
)
requests = table(
    "verification_requests",
    tenant(),
    user(),
    Column("member_id", Uuid, nullable=False),
    Composite(
        ["organization_id", "member_id"], ["organization_members.organization_id", "organization_members.id"]
    ),
    Column("credential_id", Uuid, nullable=False),
    Composite(["user_id", "credential_id"], ["identity_credentials.user_id", "identity_credentials.id"]),
    field("purpose"),
    field("claim"),
    timestamp("expires_at"),
    expiry(),
    Unique("organization_id", "id"),
    Check("length(trim(purpose))>0 AND length(trim(claim))>0", name="scope"),
)


def request_link() -> Composite:
    return Composite(
        ["organization_id", "request_id"],
        ["verification_requests.organization_id", "verification_requests.id"],
    )


consents = table(
    "consent_records",
    tenant(),
    Column("request_id", Uuid, nullable=False, unique=True),
    request_link(),
    Column("approved", Boolean, nullable=False),
    Unique("organization_id", "request_id", "approved"),
)
grants = table(
    "disclosure_grants",
    tenant(),
    Column("request_id", Uuid, nullable=False, unique=True),
    Column("approved", Boolean, nullable=False),
    Check("approved", name="approval_required"),
    Composite(
        ["organization_id", "request_id", "approved"],
        ["consent_records.organization_id", "consent_records.request_id", "consent_records.approved"],
    ),
)
table(
    "verification_receipts",
    tenant(),
    Column("request_id", Uuid, nullable=False),
    request_link(),
    field("audience"),
    Check("audience IN ('wallet','verifier')", name="audience"),
    Unique("request_id", "audience"),
)
for event in ("audit_events", "risk_events"):
    table(event, tenant(), field("event_code"), timestamp("expires_at"), expiry())
table("notifications", user(), field("template_code"), timestamp("expires_at"), expiry())
commands = table(
    "commands",
    tenant(),
    Column("member_id", Uuid, nullable=False),
    Composite(
        ["organization_id", "member_id"], ["organization_members.organization_id", "organization_members.id"]
    ),
    field("operation"),
    Column("retry_key", Uuid, nullable=False),
    Column("fingerprint", LargeBinary, nullable=False),
    Check("octet_length(fingerprint)=32", name="digest"),
    Unique("organization_id", "member_id", "operation", "retry_key"),
    timestamp("expires_at"),
    expiry(),
)
jobs = table(
    "outbox",
    ref("command_id", "commands"),
    Unique("command_id"),
    Column("completed_at", DateTime(timezone=True)),
    Column("attempts", Integer, server_default=text("0"), nullable=False),
    Check("attempts>=0", name="attempts"),
)
Index("ix_outbox_pending", jobs.c.created_at, jobs.c.id, postgresql_where=jobs.c.completed_at.is_(None))
Index("ix_requests_timeline", requests.c.organization_id, requests.c.created_at, requests.c.id)

contacts = table(
    "registration_contacts",
    user(),
    field("channel", 8),
    Column("destination", Uuid, nullable=False),
    Column("verified_at", DateTime(timezone=True)),
    Check("channel IN ('email','mobile')", name="channel"),
    Unique("user_id", "channel"),
    Unique("channel", "destination"),
)
challenges = table(
    "contact_challenges",
    ref("contact_id", "registration_contacts"),
    Column("verifier", LargeBinary),
    Column("attempts", Integer, nullable=False, server_default=text("0")),
    timestamp("expires_at"),
    expiry(),
    Check("attempts BETWEEN 0 AND 5", name="attempt_limit"),
    Check("verifier IS NULL OR octet_length(verifier)=32", name="digest"),
)
Index(
    "ix_contact_open",
    challenges.c.contact_id,
    unique=True,
    postgresql_where=challenges.c.verifier.is_not(None),
)
Index("ix_contact_window", challenges.c.contact_id, challenges.c.created_at)

sessions_table = metadata.tables["sessions"]
authenticators = metadata.tables["authenticators"]
passkeys = table(
    "passkeys",
    ref("authenticator_id", "authenticators"),
    Unique("authenticator_id"),
    Column("credential", LargeBinary, unique=True, nullable=False),
    Column("public_key", LargeBinary, nullable=False),
    Column("counter", BigInteger, nullable=False),
    Check("counter >= 0", name="counter"),
    Check("octet_length(credential) BETWEEN 1 AND 1023", name="key_length"),
)
session_handles = table(
    "session_handles",
    ref("session_id", "sessions"),
    Unique("session_id"),
    Column("digest", LargeBinary, unique=True, nullable=False),
    Check("octet_length(digest)=32", name="digest"),
)
ceremonies = table(
    "passkey_ceremonies",
    user(),
    field("purpose", 16),
    Check("purpose IN ('enroll','login','step_up')", name="purpose"),
    Column("challenge", LargeBinary, nullable=False, unique=True),
    Column("consumed_at", DateTime(timezone=True)),
    timestamp("expires_at"),
    expiry(),
)

recovery_keys = table(
    "recovery_keys",
    user(),
    Unique("user_id"),
    Column("digest", LargeBinary, unique=True, nullable=False),
    Column("credential", LargeBinary, unique=True, nullable=False),
    Column("public_key", LargeBinary, nullable=False),
    Column("counter", BigInteger, nullable=False),
    Column("handle", Uuid, nullable=False, unique=True),
    Check("octet_length(digest)=32 AND counter>=0", name="valid_key"),
)

issuer_fixtures = table(
    "issuer_fixtures",
    user(),
    Column("credential_id", Uuid, nullable=False),
    Composite(["user_id", "credential_id"], ["identity_credentials.user_id", "identity_credentials.id"]),
    Unique("credential_id"),
    field("kind"),
    Column("approved", Boolean, nullable=False, server_default=text("false")),
)

qr = table(
    "qr_transactions",
    user(),
    Column("credential_id", Uuid, nullable=False),
    Composite(["user_id", "credential_id"], ["identity_credentials.user_id", "identity_credentials.id"]),
    Column("digest", LargeBinary, nullable=False, unique=True),
    Check("octet_length(digest)=32", name="digest_size"),
    Column("request_id", Uuid, ForeignKey("verification_requests.id"), unique=True),
    Column("retry_id", Uuid),
    Column("binding", LargeBinary),
    Check("(request_id IS NULL)=(binding IS NULL)", name="binding"),
    field("state"),
    Check(
        "state IN ('generated','pending','approved','rejected','cancelled','revoked','consumed')",
        name="state",
    ),
    Check("(state='consumed')=(retry_id IS NOT NULL)", name="retry"),
    Check(
        "state NOT IN ('pending','approved','rejected','consumed') OR request_id IS NOT NULL", name="bound"
    ),
    timestamp("expires_at"),
    expiry(),
)

# Only synthetic fixture keys are stored. Legacy rows without provenance fail closed.
organizations.append_column(Column("profile_code", String(40)))
issuer_fixtures.append_column(Column("evidence_code", String(40)))
requests.append_column(Column("profile_code", String(40)))
requests.append_column(Column("evidence_digest", LargeBinary))
released = table(
    "released_claims",
    tenant(),
    Column("request_id", Uuid, nullable=False, unique=True),
    request_link(),
    field("value", 100),
    timestamp("expires_at"),
    expiry(),
)

reviewers = table(
    "organization_reviewers",
    user(),
    Unique("user_id"),
    Column("duty", String(24), nullable=False, server_default="reviewer"),
    Check("duty IN ('reviewer','risk','support','audit')", name="duty"),
)
applications = table(
    "business_applications",
    tenant(),
    user(),
    field("profile_code"),
    Unique("organization_id"),
    Column("reviewer_id", Uuid, ForeignKey("organization_reviewers.id")),
    Column("reviewed_at", DateTime(timezone=True)),
    Column("verified_at", DateTime(timezone=True)),
    Check("(reviewer_id IS NULL)=(reviewed_at IS NULL)", name="review_pair"),
)
addresses = table("staff_addresses", user(), Unique("user_id"), timestamp("expires_at"), expiry())
invitations = table(
    "staff_invitations",
    tenant(),
    user(),
    field("status"),
    Check("status IN ('pending','accepted','declined','cancelled')", name="status"),
    timestamp("expires_at"),
    expiry(),
)
Index(
    "ix_staff_single_pending",
    invitations.c.organization_id,
    invitations.c.user_id,
    unique=True,
    postgresql_where=invitations.c.status == "pending",
)

cases = table(
    "admin_cases",
    field("kind"),
    field("state"),
    Column("subject", Uuid),
    Column("card", Uuid),
    timestamp("expires_at"),
    expiry(),
    Check("kind IN ('support','incident','fraud','credential')", name="kind"),
    Check("state IN ('open','working','held','resolved')", name="state"),
)
proposals = table(
    "admin_proposals",
    user(),
    field("operation"),
    Column("target", Uuid, nullable=False),
    timestamp("expires_at"),
    expiry(),
    Unique("target"),
)
journal = table(
    "admin_journal",
    Column("actor", Uuid),
    field("operation"),
    Column("target", Uuid),
    timestamp("expires_at"),
    expiry(),
)

developers = table(
    "developer_accounts",
    tenant(),
    user(),
    Unique("organization_id"),
    Column("digest", LargeBinary, unique=True),
    timestamp("expires_at"),
    Column("used", Integer, nullable=False),
    field("review"),
    Check("review IN ('none','pending','approved','declined')", name="review"),
    Check("used BETWEEN 0 AND 100", name="quota"),
)
