"""add assessments and assessment_results tables

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-05

NOTE: hand-written, not produced by `alembic revision --autogenerate`, because
this was built in a sandbox with no network access to install alembic/sqlalchemy
or run against Postgres. Run `alembic upgrade head` locally against a real DB
and eyeball the resulting schema (\\d assessments, \\d assessment_results)
against models.py before trusting this. No new ENUM types are involved.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "assessments",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column("drive_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("drives.id"), nullable=False),
        sa.Column("title", sa.String(200), nullable=False),
        sa.Column("questions_json", postgresql.JSONB, nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("drive_id", name="uq_assessments_drive_id"),
    )

    op.create_table(
        "assessment_results",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "assessment_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("assessments.id"), nullable=False
        ),
        sa.Column("student_id", postgresql.UUID(as_uuid=True), sa.ForeignKey("students.id"), nullable=False),
        sa.Column("score", sa.Integer, nullable=False),
        sa.Column("total_questions", sa.Integer, nullable=False),
        sa.Column("submitted_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("assessment_id", "student_id", name="uq_assessment_results_assessment_student"),
        sa.CheckConstraint("score >= 0 AND score <= total_questions", name="ck_assessment_results_score_range"),
    )
    op.create_index("ix_assessment_results_student_id", "assessment_results", ["student_id"])


def downgrade() -> None:
    op.drop_index("ix_assessment_results_student_id", table_name="assessment_results")
    op.drop_table("assessment_results")
    op.drop_table("assessments")
