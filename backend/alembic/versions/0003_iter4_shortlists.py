"""iter4 shortlists (FR-10)

Revision ID: 0003
Revises: 0002
"""
from typing import Sequence, Union

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

from app.enums import DATA_SOURCE, check_in

revision: str = "0003"
down_revision: Union[str, Sequence[str], None] = "0002"
branch_labels = None
depends_on = None


def _owned() -> list:
    return [
        sa.Column("organization_id", sa.Integer(), sa.ForeignKey("organization.id", ondelete="RESTRICT"), nullable=True),
        sa.Column("data_source", sa.String(20), server_default="CRO", nullable=False),
        sa.Column("source_ref", sa.Text(), nullable=True),
        sa.Column("created_by", sa.Integer(), sa.ForeignKey("app_user.id", ondelete="SET NULL"), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "shortlist",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(200), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("indication_id", sa.Integer(), sa.ForeignKey("indication.id", ondelete="SET NULL"), nullable=True),
        sa.Column("search_profile", postgresql.JSONB(), nullable=False),
        *_owned(),
        sa.CheckConstraint(check_in("data_source", DATA_SOURCE), name="ck_shortlist_data_source"),
    )
    op.create_index("ix_shortlist_organization_id", "shortlist", ["organization_id"])
    op.create_index("ix_shortlist_indication_id", "shortlist", ["indication_id"])
    op.create_table(
        "shortlist_item",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("shortlist_id", sa.Integer(), sa.ForeignKey("shortlist.id", ondelete="CASCADE"), nullable=False),
        sa.Column("site_id", sa.Integer(), sa.ForeignKey("site.id", ondelete="CASCADE"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("snapshot", postgresql.JSONB(), nullable=True),
        *_owned(),
        sa.CheckConstraint(check_in("data_source", DATA_SOURCE), name="ck_shortlist_item_data_source"),
        sa.UniqueConstraint("shortlist_id", "site_id", name="uq_shortlist_site"),
    )
    for col in ("organization_id", "shortlist_id", "site_id"):
        op.create_index(f"ix_shortlist_item_{col}", "shortlist_item", [col])


def downgrade() -> None:
    op.drop_table("shortlist_item")
    op.drop_table("shortlist")
