"""courses: rename max_enrollments -> course_capacity

A pure rename (data kept): the column and its CHECK constraint. The course.*.v1 event
now carries ``course_capacity``, plus ``max_enrollments`` as a deprecated duplicate.

Revision ID: c5f1a8d3e927
Revises: b8e3d5f2a417
Create Date: 2026-12-09 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "c5f1a8d3e927"
down_revision: Union[str, Sequence[str], None] = "b8e3d5f2a417"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column("courses", "max_enrollments", new_column_name="course_capacity")
    op.execute(
        "ALTER TABLE courses RENAME CONSTRAINT ck_courses_max_enrollments_positive"
        " TO ck_courses_course_capacity_positive"
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.execute(
        "ALTER TABLE courses RENAME CONSTRAINT ck_courses_course_capacity_positive"
        " TO ck_courses_max_enrollments_positive"
    )
    op.alter_column("courses", "course_capacity", new_column_name="max_enrollments")
