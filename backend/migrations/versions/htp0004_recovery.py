"""recovery

Revision ID: htp0004
Revises: htp0003
Create Date: 2026-12-29 23:12:28.371982

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "htp0004"
down_revision: str | Sequence[str] | None = "htp0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "recovery_keys",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("digest", sa.LargeBinary(), nullable=False),
        sa.Column("credential", sa.LargeBinary(), nullable=False),
        sa.Column("public_key", sa.LargeBinary(), nullable=False),
        sa.Column("counter", sa.BigInteger(), nullable=False),
        sa.Column("handle", sa.Uuid(), nullable=False),
        sa.CheckConstraint("octet_length(digest)=32 AND counter>=0", name=op.f("ck_recovery_keys_valid_key")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_recovery_keys_user_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_recovery_keys")),
        sa.UniqueConstraint("credential", name=op.f("uq_recovery_keys_credential")),
        sa.UniqueConstraint("digest", name=op.f("uq_recovery_keys_digest")),
        sa.UniqueConstraint("handle", name=op.f("uq_recovery_keys_handle")),
        sa.UniqueConstraint("user_id", name=op.f("uq_recovery_keys_user_id")),
    )
    op.create_index(op.f("ix_recovery_keys_user_id"), "recovery_keys", ["user_id"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_recovery_keys_user_id"), table_name="recovery_keys")
    op.drop_table("recovery_keys")
