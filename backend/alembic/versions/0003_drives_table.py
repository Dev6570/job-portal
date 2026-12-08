"""add drives table

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-17

NOTE: hand-written, not produced by `alembic revision --autogenerate`, because
this was built in a sandbox with no network access to install alembic/sqlalchemy
or run against Postgres. Run `alembic upgrade head` locally against a real DB
and eyeball the resulting schema against models.py before trusting this.

The two Postgres ENUMs follow the same pattern as 0001's userrole: declared
with create_type=False and created explicitly with checkfirst=True, so
op.create_table() does not try to create them a second time.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

drive_type_enum = postgresql.ENUM("job", "internship", name="drivetype", create_type=False)
drive_status_enum = postgresql.ENUM("open", "closed", name="drivestatus", create_type=False)


def upgrade() -> None:
    bind = op.get_bind()
    drive_type_enum.create(bind, checkfirst=True)
    drive_status_enum.create(bind, checkfirst=True)

    op.create_table(
        "drives",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("company_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("companies.id"), nullable=False),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("type", drive_type_enum, nullable=False),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column("ctc_or_stipend", sa.String(100), nullable=True),
        sa.Column("eligibility_rules_json", postgresql.JSONB, nullable=False, server_default=sa.text("'{}'::jsonb")),
        sa.Column("deadline", sa.DateTime(timezone=True), nullable=False),
        sa.Column("status", drive_status_enum, nullable=False, server_default="open"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_drives_company_id", "drives", ["company_id"])


def downgrade() -> None:
    op.drop_index("ix_drives_company_id", table_name="drives")
    op.drop_table("drives")
    drive_status_enum.drop(op.get_bind(), checkfirst=True)
    drive_type_enum.drop(op.get_bind(), checkfirst=True)
