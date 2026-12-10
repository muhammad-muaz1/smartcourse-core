"""course_cache: rename max_enrollments -> course_capacity

A pure rename (data kept). Matches course's column; the consumer fills it from the
event's ``course_capacity``, falling back to the deprecated ``max_enrollments``.

Revision ID: d4b9e2f7a158
Revises: c2d8f4a6b913
Create Date: 2026-12-09 12:00:00.000000

"""

from typing import Sequence, Union

from alembic import op

# revision identifiers, used by Alembic.
revision: str = "d4b9e2f7a158"
down_revision: Union[str, Sequence[str], None] = "c2d8f4a6b913"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column("course_cache", "max_enrollments", new_column_name="course_capacity")


def downgrade() -> None:
    """Downgrade schema."""
    op.alter_column("course_cache", "course_capacity", new_column_name="max_enrollments")
