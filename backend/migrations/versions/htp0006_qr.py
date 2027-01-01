"""qr

Revision ID: htp0006
Revises: htp0005
Create Date: 2026-12-29 23:35:36.775762

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "htp0006"
down_revision: str | Sequence[str] | None = "htp0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "qr_transactions",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("credential_id", sa.Uuid(), nullable=False),
        sa.Column("digest", sa.LargeBinary(), nullable=False),
        sa.Column("request_id", sa.Uuid(), nullable=True),
        sa.Column("retry_id", sa.Uuid(), nullable=True),
        sa.Column("binding", sa.LargeBinary(), nullable=True),
        sa.Column("state", sa.String(length=48), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "(state='consumed')=(retry_id IS NOT NULL)", name=op.f("ck_qr_transactions_retry")
        ),
        sa.CheckConstraint("(request_id IS NULL)=(binding IS NULL)", name=op.f("ck_qr_transactions_binding")),
        sa.CheckConstraint(
            "state IN ('generated','pending','approved','rejected','cancelled','revoked','consumed')",
            name=op.f("ck_qr_transactions_state"),
        ),
        sa.CheckConstraint(
            "state NOT IN ('pending','approved','rejected','consumed') OR request_id IS NOT NULL",
            name=op.f("ck_qr_transactions_bound"),
        ),
        sa.CheckConstraint("expires_at > created_at", name=op.f("ck_qr_transactions_positive_lifetime")),
        sa.CheckConstraint("octet_length(digest)=32", name=op.f("ck_qr_transactions_digest_size")),
        sa.ForeignKeyConstraint(
            ["request_id"], ["verification_requests.id"], name=op.f("fk_qr_transactions_request_id")
        ),
        sa.ForeignKeyConstraint(
            ["user_id", "credential_id"],
            ["identity_credentials.user_id", "identity_credentials.id"],
            name=op.f("fk_qr_transactions_user_id_credential_id"),
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_qr_transactions_user_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_qr_transactions")),
        sa.UniqueConstraint("digest", name=op.f("uq_qr_transactions_digest")),
        sa.UniqueConstraint("request_id", name=op.f("uq_qr_transactions_request_id")),
    )
    op.create_index(op.f("ix_qr_transactions_user_id"), "qr_transactions", ["user_id"], unique=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_qr_transactions_user_id"), table_name="qr_transactions")
    op.drop_table("qr_transactions")
