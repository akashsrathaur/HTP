"""contact_checks

Revision ID: htp0002
Revises: htp0001
Create Date: 2026-12-29 22:57:16.752989

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "htp0002"
down_revision: str | Sequence[str] | None = "htp0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "registration_contacts",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("channel", sa.String(length=8), nullable=False),
        sa.Column("destination", sa.Uuid(), nullable=False),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint("channel IN ('email','mobile')", name=op.f("ck_registration_contacts_channel")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_registration_contacts_user_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_registration_contacts")),
        sa.UniqueConstraint(
            "channel", "destination", name=op.f("uq_registration_contacts_channel_destination")
        ),
        sa.UniqueConstraint("user_id", "channel", name=op.f("uq_registration_contacts_user_id_channel")),
    )
    op.create_index(
        op.f("ix_registration_contacts_user_id"), "registration_contacts", ["user_id"], unique=False
    )
    op.create_table(
        "contact_challenges",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("contact_id", sa.Uuid(), nullable=False),
        sa.Column("verifier", sa.LargeBinary(), nullable=True),
        sa.Column("attempts", sa.Integer(), server_default=sa.text("0"), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("attempts BETWEEN 0 AND 5", name=op.f("ck_contact_challenges_attempt_limit")),
        sa.CheckConstraint("expires_at > created_at", name=op.f("ck_contact_challenges_positive_lifetime")),
        sa.CheckConstraint(
            "verifier IS NULL OR octet_length(verifier)=32", name=op.f("ck_contact_challenges_digest")
        ),
        sa.ForeignKeyConstraint(
            ["contact_id"], ["registration_contacts.id"], name=op.f("fk_contact_challenges_contact_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_contact_challenges")),
    )
    op.create_index(
        op.f("ix_contact_challenges_contact_id"), "contact_challenges", ["contact_id"], unique=False
    )
    op.create_index(
        "ix_contact_open",
        "contact_challenges",
        ["contact_id"],
        unique=True,
        postgresql_where=sa.text("verifier IS NOT NULL"),
    )
    op.create_index("ix_contact_window", "contact_challenges", ["contact_id", "created_at"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index("ix_contact_window", table_name="contact_challenges")
    op.drop_index(
        "ix_contact_open", table_name="contact_challenges", postgresql_where=sa.text("verifier IS NOT NULL")
    )
    op.drop_index(op.f("ix_contact_challenges_contact_id"), table_name="contact_challenges")
    op.drop_table("contact_challenges")
    op.drop_index(op.f("ix_registration_contacts_user_id"), table_name="registration_contacts")
    op.drop_table("registration_contacts")
