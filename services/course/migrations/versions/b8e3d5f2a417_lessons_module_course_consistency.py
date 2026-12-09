"""lessons: pin course_id to the module's course

``lessons.course_id`` is denormalised from the module so course-wide reads are one
indexed query. Until now nothing stopped it disagreeing with ``course_modules.course_id``.
Replace the plain ``module_id`` foreign key with a composite one on
``(module_id, course_id)`` -> ``course_modules(id, course_id)`` so the copy can't drift.

Any row that has already drifted is repaired first, treating the module as the source of
truth: a lesson belongs to the course its module belongs to.

Revision ID: b8e3d5f2a417
Revises: a4c7e2b91f36
Create Date: 2026-12-08 10:00:00.000000

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "b8e3d5f2a417"
down_revision: Union[str, Sequence[str], None] = "a4c7e2b91f36"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

FK_NAME = "fk_lessons_module_id_course_modules"
UQ_NAME = "uq_course_modules_id_course_id"


def upgrade() -> None:
    """Upgrade schema."""
    op.execute(
        "UPDATE lessons AS l SET course_id = m.course_id "
        "FROM course_modules AS m "
        "WHERE l.module_id = m.id AND l.course_id <> m.course_id"
    )
    op.create_unique_constraint(UQ_NAME, "course_modules", ["id", "course_id"])
    op.drop_constraint(FK_NAME, "lessons", type_="foreignkey")
    op.create_foreign_key(
        FK_NAME,
        "lessons",
        "course_modules",
        ["module_id", "course_id"],
        ["id", "course_id"],
        ondelete="CASCADE",
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_constraint(FK_NAME, "lessons", type_="foreignkey")
    op.create_foreign_key(
        FK_NAME, "lessons", "course_modules", ["module_id"], ["id"], ondelete="CASCADE"
    )
    op.drop_constraint(UQ_NAME, "course_modules", type_="unique")
