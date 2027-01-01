"""organization

Revision ID: htp0008
Revises: htp0007
Create Date: 2026-12-30 11:37:31.598131

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

# revision identifiers, used by Alembic.
revision: str = "htp0008"
down_revision: str | Sequence[str] | None = "htp0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "organization_reviewers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_organization_reviewers_user_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_organization_reviewers")),
        sa.UniqueConstraint("user_id", name=op.f("uq_organization_reviewers_user_id")),
    )
    op.create_index(
        op.f("ix_organization_reviewers_user_id"), "organization_reviewers", ["user_id"], unique=False
    )
    op.create_table(
        "staff_addresses",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("expires_at > created_at", name=op.f("ck_staff_addresses_positive_lifetime")),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_staff_addresses_user_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_staff_addresses")),
        sa.UniqueConstraint("user_id", name=op.f("uq_staff_addresses_user_id")),
    )
    op.create_index(op.f("ix_staff_addresses_user_id"), "staff_addresses", ["user_id"], unique=False)
    op.create_table(
        "staff_invitations",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=48), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint(
            "status IN ('pending','accepted','declined','cancelled')",
            name=op.f("ck_staff_invitations_status"),
        ),
        sa.CheckConstraint("expires_at > created_at", name=op.f("ck_staff_invitations_positive_lifetime")),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], name=op.f("fk_staff_invitations_organization_id")
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_staff_invitations_user_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_staff_invitations")),
    )
    op.create_index(
        op.f("ix_staff_invitations_organization_id"), "staff_invitations", ["organization_id"], unique=False
    )
    op.create_index(op.f("ix_staff_invitations_user_id"), "staff_invitations", ["user_id"], unique=False)
    op.create_index(
        "ix_staff_single_pending",
        "staff_invitations",
        ["organization_id", "user_id"],
        unique=True,
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.create_table(
        "business_applications",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("profile_code", sa.String(length=48), nullable=False),
        sa.Column("reviewer_id", sa.Uuid(), nullable=True),
        sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("verified_at", sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "(reviewer_id IS NULL)=(reviewed_at IS NULL)", name=op.f("ck_business_applications_review_pair")
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"], ["organizations.id"], name=op.f("fk_business_applications_organization_id")
        ),
        sa.ForeignKeyConstraint(
            ["reviewer_id"], ["organization_reviewers.id"], name=op.f("fk_business_applications_reviewer_id")
        ),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], name=op.f("fk_business_applications_user_id")),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_business_applications")),
        sa.UniqueConstraint("organization_id", name=op.f("uq_business_applications_organization_id")),
    )
    op.create_index(
        op.f("ix_business_applications_organization_id"),
        "business_applications",
        ["organization_id"],
        unique=False,
    )
    op.create_index(
        op.f("ix_business_applications_user_id"), "business_applications", ["user_id"], unique=False
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f("ix_business_applications_user_id"), table_name="business_applications")
    op.drop_index(op.f("ix_business_applications_organization_id"), table_name="business_applications")
    op.drop_table("business_applications")
    op.drop_index(
        "ix_staff_single_pending",
        table_name="staff_invitations",
        postgresql_where=sa.text("status = 'pending'"),
    )
    op.drop_index(op.f("ix_staff_invitations_user_id"), table_name="staff_invitations")
    op.drop_index(op.f("ix_staff_invitations_organization_id"), table_name="staff_invitations")
    op.drop_table("staff_invitations")
    op.drop_index(op.f("ix_staff_addresses_user_id"), table_name="staff_addresses")
    op.drop_table("staff_addresses")
    op.drop_index(op.f("ix_organization_reviewers_user_id"), table_name="organization_reviewers")
    op.drop_table("organization_reviewers")
