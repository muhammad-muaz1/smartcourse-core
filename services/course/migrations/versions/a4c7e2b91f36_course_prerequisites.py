"""course_prerequisites

A course can require other courses to be completed before a student enrols. course owns
the set (PUT /courses/{id}/prerequisites); learning enforces it from the
``prerequisite_course_ids`` carried in every course.*.v1 snapshot.

Revision ID: a4c7e2b91f36
Revises: 7f1b9a3c0d58
Create Date: 2026-12-04 10:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "a4c7e2b91f36"
down_revision: Union[str, Sequence[str], None] = "7f1b9a3c0d58"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "course_prerequisites",
        sa.Column("course_id", sa.Uuid(), nullable=False),
        sa.Column("prerequisite_course_id", sa.Uuid(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint(
            "course_id <> prerequisite_course_id",
            name=op.f("ck_course_prerequisites_not_self"),
        ),
        sa.ForeignKeyConstraint(
            ["course_id"],
            ["courses.id"],
            name=op.f("fk_course_prerequisites_course_id_courses"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["prerequisite_course_id"],
            ["courses.id"],
            name=op.f("fk_course_prerequisites_prerequisite_course_id_courses"),
            ondelete="CASCADE",
        ),
        sa.PrimaryKeyConstraint(
            "course_id", "prerequisite_course_id", name=op.f("pk_course_prerequisites")
        ),
    )
    op.create_index(
        op.f("ix_course_prerequisites_prerequisite_course_id"),
        "course_prerequisites",
        ["prerequisite_course_id"],
        unique=False,
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(
        op.f("ix_course_prerequisites_prerequisite_course_id"),
        table_name="course_prerequisites",
    )
    op.drop_table("course_prerequisites")
