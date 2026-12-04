"""Course prerequisites: which courses a student must complete before enrolling.

course owns the set; learning enforces it. The set rides in every ``course.*.v1``
snapshot (``prerequisite_course_ids``), so learning's enrolment check stays local — no
call back here on the hot path.

Rules:
- Only the owning instructor or an admin replaces the set, in any status but
  ``publishing``/``archived`` (same as metadata: adding a prerequisite to a live course
  is a catalogue change, not a content change).
- A prerequisite must exist and not be archived — an archived course can never be
  completed by a new student, so it would lock the course forever.
- No cycles: A requires B requires A would make both unenrollable.
"""

import uuid
from collections.abc import Sequence

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from platform_core.exceptions import BusinessRuleError, FieldError
from src.modules.courses.events import prerequisite_ids, record_course_event
from src.modules.courses.models import Course, CoursePrerequisite, CourseStatus
from src.modules.courses.service.courses import (
    CourseNotEditableError,
    ensure_can_modify,
    get_course_for_update,
    get_course_or_404,
)


class InvalidPrerequisiteError(BusinessRuleError):
    code = "INVALID_PREREQUISITE"


class PrerequisiteCycleError(BusinessRuleError):
    code = "PREREQUISITE_CYCLE"


async def _courses_in_order(session: AsyncSession, ids: Sequence[uuid.UUID]) -> list[Course]:
    if not ids:
        return []
    rows = await session.execute(select(Course).where(Course.id.in_(ids)))
    by_id = {course.id: course for course in rows.scalars()}
    return [by_id[i] for i in ids if i in by_id]


async def list_prerequisites(session: AsyncSession, course_id: uuid.UUID) -> list[Course]:
    await get_course_or_404(session, course_id)
    return await _courses_in_order(session, await prerequisite_ids(session, course_id))


async def _reaches(session: AsyncSession, starts: Sequence[uuid.UUID], target: uuid.UUID) -> bool:
    """Whether ``target`` is reachable from any of ``starts`` along existing
    prerequisite edges — i.e. whether making ``target`` depend on them closes a loop.
    Breadth-first, one query per level; prerequisite chains are short."""
    seen: set[uuid.UUID] = set(starts)
    frontier = list(starts)
    while frontier:
        if target in frontier:
            return True
        rows = await session.execute(
            select(CoursePrerequisite.prerequisite_course_id).where(
                CoursePrerequisite.course_id.in_(frontier)
            )
        )
        frontier = [i for i in rows.scalars() if i not in seen]
        seen.update(frontier)
    return False


async def replace_prerequisites(
    session: AsyncSession,
    course_id: uuid.UUID,
    *,
    current_user_id: uuid.UUID,
    role: str,
    prerequisite_course_ids: Sequence[uuid.UUID],
) -> list[Course]:
    course = await get_course_for_update(session, course_id)
    ensure_can_modify(
        course, current_user_id=current_user_id, role=role, action="change prerequisites of"
    )
    if course.status in (CourseStatus.PUBLISHING, CourseStatus.ARCHIVED):
        raise CourseNotEditableError(
            f"Prerequisites can't be changed while the course is {course.status.value}"
        )

    wanted = list(dict.fromkeys(prerequisite_course_ids))  # dedupe, keep order
    if course_id in wanted:
        raise InvalidPrerequisiteError("A course can't be its own prerequisite")

    found = await _courses_in_order(session, wanted)
    found_ids = {c.id for c in found}
    problems = [
        FieldError(field=str(i), message="Course not found") for i in wanted if i not in found_ids
    ] + [
        FieldError(field=str(c.id), message=f"'{c.title}' is archived")
        for c in found
        if c.status == CourseStatus.ARCHIVED
    ]
    if problems:
        raise InvalidPrerequisiteError("Some prerequisites can't be used", details=problems)

    current = await prerequisite_ids(session, course_id)
    if set(current) == set(wanted):
        return found  # PUT is idempotent: same set, no write, no event.

    if await _reaches(session, wanted, course_id):
        raise PrerequisiteCycleError(
            "That would create a circular prerequisite chain — one of these courses "
            "already requires this course"
        )

    await session.execute(
        delete(CoursePrerequisite).where(CoursePrerequisite.course_id == course_id)
    )
    session.add_all(
        CoursePrerequisite(course_id=course_id, prerequisite_course_id=i) for i in wanted
    )
    await session.flush()
    await record_course_event(session, course, "course.updated.v1")
    # Re-read so the response is in the same order every later GET returns.
    return await _courses_in_order(session, await prerequisite_ids(session, course_id))
