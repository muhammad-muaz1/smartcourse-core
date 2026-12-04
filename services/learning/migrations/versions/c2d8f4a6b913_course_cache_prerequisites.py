"""course_cache.prerequisite_course_ids

Enrolment now checks prerequisites against learning's own completed enrollments; the
required course ids arrive in course.*.v1 snapshots. Existing rows start empty, which is
correct: no course had prerequisites before course started publishing them.

Revision ID: c2d8f4a6b913
Revises: 9e3f5a1c7d24
Create Date: 2026-12-04 10:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "c2d8f4a6b913"
down_revision: Union[str, Sequence[str], None] = "9e3f5a1c7d24"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "course_cache",
        sa.Column(
            "prerequisite_course_ids",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'::jsonb"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        op.f("ck_course_cache_prerequisite_course_ids_is_array"),
        "course_cache",
        "jsonb_typeof(prerequisite_course_ids) = 'array'",
    )


def downgrade() -> None:
    op.drop_constraint(
        op.f("ck_course_cache_prerequisite_course_ids_is_array"),
        "course_cache",
        type_="check",
    )
    op.drop_column("course_cache", "prerequisite_course_ids")
