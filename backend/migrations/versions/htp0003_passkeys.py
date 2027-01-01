"""passkeys

Revision ID: htp0003
Revises: htp0002
Create Date: 2026-12-29 22:59:09.171328

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "htp0003"
down_revision: str | Sequence[str] | None = "htp0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "passkey_ceremonies",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("purpose", sa.String(length=16), nullable=False),
        sa.Column("challenge", sa.LargeBinary(), nullable=False),
        sa.Column("consumed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "purpose IN ('enroll','login','step_up')", name=op.f("ck_passkey_ceremonies_purpose")
        ),
        sa.CheckConstraint("expires_at > created_at", name=op.f("ck_passkey_ceremonies_positive_lifetime")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_passkey_ceremonies_user_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_passkey_ceremonies")),
        sa.UniqueConstraint("challenge", name=op.f("uq_passkey_ceremonies_challenge")),
    )
    op.create_index(op.f("ix_passkey_ceremonies_user_id"), "passkey_ceremonies", ["user_id"], unique=False)
    op.create_table(
        "passkeys",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("authenticator_id", sa.Uuid(), nullable=False),
        sa.Column("credential", sa.LargeBinary(), nullable=False),
        sa.Column("public_key", sa.LargeBinary(), nullable=False),
        sa.Column("counter", sa.BigInteger(), nullable=False),
        sa.CheckConstraint("counter >= 0", name=op.f("ck_passkeys_counter")),
        sa.CheckConstraint(
            "octet_length(credential) BETWEEN 1 AND 1023", name=op.f("ck_passkeys_key_length")
        ),
        sa.ForeignKeyConstraint(
            ["authenticator_id"], ["authenticators.id"], name=op.f("fk_passkeys_authenticator_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_passkeys")),
        sa.UniqueConstraint("authenticator_id", name=op.f("uq_passkeys_authenticator_id")),
        sa.UniqueConstraint("credential", name=op.f("uq_passkeys_credential")),
    )
    op.create_index(op.f("ix_passkeys_authenticator_id"), "passkeys", ["authenticator_id"], unique=False)
    op.create_table(
        "session_handles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("session_id", sa.Uuid(), nullable=False),
        sa.Column("digest", sa.LargeBinary(), nullable=False),
        sa.CheckConstraint("octet_length(digest)=32", name=op.f("ck_session_handles_digest")),
        sa.ForeignKeyConstraint(["session_id"], ["sessions.id"], name=op.f("fk_session_handles_session_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_session_handles")),
        sa.UniqueConstraint("digest", name=op.f("uq_session_handles_digest")),
        sa.UniqueConstraint("session_id", name=op.f("uq_session_handles_session_id")),
    )
    op.create_index(op.f("ix_session_handles_session_id"), "session_handles", ["session_id"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_session_handles_session_id"), table_name="session_handles")
    op.drop_table("session_handles")
    op.drop_index(op.f("ix_passkeys_authenticator_id"), table_name="passkeys")
    op.drop_table("passkeys")
    op.drop_index(op.f("ix_passkey_ceremonies_user_id"), table_name="passkey_ceremonies")
    op.drop_table("passkey_ceremonies")
