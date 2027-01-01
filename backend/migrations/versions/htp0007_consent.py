"""consent

Revision ID: htp0007
Revises: htp0006
Create Date: 2026-12-30 11:22:15.193987

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "htp0007"
down_revision: str | Sequence[str] | None = "htp0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "released_claims",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=False),
        sa.Column("value", sa.String(length=100), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("expires_at > created_at", name=op.f("ck_released_claims_positive_lifetime")),
        sa.ForeignKeyConstraint(
            ["organization_id", "request_id"],
            ["verification_requests.organization_id", "verification_requests.id"],
            name=op.f("fk_released_claims_organization_id_request_id"),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], name=op.f("fk_released_claims_organization_id")
        ),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_released_claims")),
        sa.UniqueConstraint("request_id", name=op.f("uq_released_claims_request_id")),
    )
    op.create_index(
        op.f("ix_released_claims_organization_id"), "released_claims", ["organization_id"], unique=False
    )
    op.add_column("issuer_fixtures", sa.Column("evidence_code", sa.String(length=40), nullable=True))
    op.add_column("organizations", sa.Column("profile_code", sa.String(length=40), nullable=True))
    op.add_column("verification_requests", sa.Column("profile_code", sa.String(length=40), nullable=True))
    op.add_column("verification_requests", sa.Column("evidence_digest", sa.LargeBinary(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column("verification_requests", "evidence_digest")
    op.drop_column("verification_requests", "profile_code")
    op.drop_column("organizations", "profile_code")
    op.drop_column("issuer_fixtures", "evidence_code")
    op.drop_index(op.f("ix_released_claims_organization_id"), table_name="released_claims")
    op.drop_table("released_claims")
