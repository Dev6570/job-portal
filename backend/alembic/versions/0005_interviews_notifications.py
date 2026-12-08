"""add interview_slots and notifications tables

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-04

NOTE: hand-written, not produced by `alembic revision --autogenerate`, because
this was built in a sandbox with no network access to install alembic/sqlalchemy
or run against Postgres. Run `alembic upgrade head` locally against a real DB
and eyeball the resulting schema (\\d interview_slots, \\d notifications) against
models.py before trusting this. No new ENUM types are involved.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "interview_slots",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("drive_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("drives.id"), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("application_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("applications.id"), nullable=True),
        sa.Column("booked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("application_id", name="uq_interview_slots_application_id"),
        sa.CheckConstraint("ends_at > starts_at", name="ck_interview_slots_end_after_start"),
    )
    op.create_index("ix_interview_slots_drive_id", "interview_slots", ["drive_id"])

    op.create_table(
        "notifications",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("user_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("users.id"), nullable=False),
        sa.Column("message", sa.Text, nullable=False),
        sa.Column("is_read", sa.Boolean, nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )
    op.create_index("ix_notifications_user_id", "notifications", ["user_id"])


def downgrade() -> None:
    op.drop_index("ix_notifications_user_id", table_name="notifications")
    op.drop_table("notifications")
    op.drop_index("ix_interview_slots_drive_id", table_name="interview_slots")
    op.drop_table("interview_slots")
