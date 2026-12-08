"""add applications table

Revision ID: 0004
Revises: 0003
Create Date: 2026-11-30

NOTE: hand-written, not produced by `alembic revision --autogenerate`, because
this was built in a sandbox with no network access to install alembic/sqlalchemy
or run against Postgres. Run `alembic upgrade head` locally against a real DB
and eyeball the resulting schema against models.py before trusting this.

The applicationstatus ENUM follows the same pattern as 0001 and 0003: declared
with create_type=False and created explicitly with checkfirst=True, so
op.create_table() does not try to create it a second time.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None

application_status_enum = postgresql.ENUM(
    "applied", "shortlisted", "interview", "selected", "rejected",
    name="applicationstatus",
    create_type=False,
)


def upgrade() -> None:
    bind = op.get_bind()
    application_status_enum.create(bind, checkfirst=True)

    op.create_table(
        "applications",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("drive_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("drives.id"), nullable=False),
        sa.Column("student_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("students.id"), nullable=False),
        sa.Column("status", application_status_enum, nullable=False, server_default="applied"),
        sa.Column("match_score", sa.Integer, nullable=True),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("drive_id", "student_id", name="uq_applications_drive_student"),
        sa.CheckConstraint(
            "match_score IS NULL OR (match_score >= 0 AND match_score <= 100)",
            name="ck_applications_match_score_range",
        ),
    )
    op.create_index("ix_applications_student_id", "applications", ["student_id"])


def downgrade() -> None:
    op.drop_index("ix_applications_student_id", table_name="applications")
    op.drop_table("applications")
    application_status_enum.drop(op.get_bind(), checkfirst=True)
