"""resume module: students.skills_json becomes JSONB, drives gain required_skills

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-05

NOTE: hand-written (see 0005/0006): built in a sandbox with no Postgres, so run
`alembic upgrade head` locally and check `\\d students` and `\\d drives`.

students.skills_json was created as TEXT in 0001 and nothing ever wrote to it.
It is converted in place with USING: NULL and blank text become NULL, anything
else is cast with ::jsonb. If a row held text that is not valid JSON the cast
fails and Postgres rolls the whole migration back (DDL is transactional), so
nothing is half-applied. Check first with:
    SELECT count(*) FROM students WHERE skills_json IS NOT NULL;

drives.required_skills is new: JSONB NOT NULL with a server default of '[]', so
every existing drive gets an empty list.
"""
from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "students",
        "skills_json",
        existing_type=sa.Text(),
        type_=postgresql.JSONB(),
        existing_nullable=True,
        postgresql_using=(
            "CASE WHEN skills_json IS NULL OR btrim(skills_json) = '' "
            "THEN NULL ELSE skills_json::jsonb END"
        ),
    )
    op.add_column(
        "drives",
        sa.Column(
            "required_skills",
            postgresql.JSONB(),
            nullable=False,
            server_default=sa.text("'[]'::jsonb"),
        ),
    )


def downgrade() -> None:
    op.drop_column("drives", "required_skills")
    op.alter_column(
        "students",
        "skills_json",
        existing_type=postgresql.JSONB(),
        type_=sa.Text(),
        existing_nullable=True,
        postgresql_using="skills_json::text",
    )
