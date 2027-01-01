"""issuer_fixtures

Revision ID: htp0005
Revises: htp0004
Create Date: 2026-12-29 23:23:37.649252

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "htp0005"
down_revision: str | Sequence[str] | None = "htp0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "issuer_fixtures",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("credential_id", sa.Uuid(), nullable=False),
        sa.Column("kind", sa.String(length=48), nullable=False),
        sa.Column("approved", sa.Boolean(), server_default=sa.text("false"), nullable=False),
        sa.ForeignKeyConstraint(
            ["user_id", "credential_id"],
            ["identity_credentials.user_id", "identity_credentials.id"],
            name=op.f("fk_issuer_fixtures_user_id_credential_id"),
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_issuer_fixtures_user_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_issuer_fixtures")),
        sa.UniqueConstraint("credential_id", name=op.f("uq_issuer_fixtures_credential_id")),
    )
    op.create_index(op.f("ix_issuer_fixtures_user_id"), "issuer_fixtures", ["user_id"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_issuer_fixtures_user_id"), table_name="issuer_fixtures")
    op.drop_table("issuer_fixtures")
