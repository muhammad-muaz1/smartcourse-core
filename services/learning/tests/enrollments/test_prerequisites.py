"""Requires Docker (testcontainers spins up a real Postgres), or SMARTCOURSE_TEST_POSTGRES_URL.
Prerequisites are enforced at enrolment against learning's own completed enrollments."""

import uuid

import pytest
from sqlalchemy import update

from src.db import postgres
from src.modules.enrollments.models import CourseCache, Enrollment, EnrollmentStatus
from src.modules.enrollments.service import enrollments as service
from src.modules.enrollments.service.enrollments import now
from tests.enrollments.helpers import apply_course_event, course_event


async def _course(title: str, **kwargs: object) -> uuid.UUID:
    course_id = uuid.uuid4()
    await apply_course_event(course_event(course_id, revision=1, title=title, **kwargs))  # type: ignore[arg-type]
    return course_id


async def _enroll(course_id: uuid.UUID, student: uuid.UUID) -> Enrollment:
    async with postgres.database.session_scope() as session:
        return await service.enroll(session, course_id=course_id, student_id=student)


async def _complete(enrollment_id: uuid.UUID) -> None:
    async with postgres.database.session_scope() as session:
        await session.execute(
            update(Enrollment)
            .where(Enrollment.id == enrollment_id)
            .values(status=EnrollmentStatus.COMPLETED, completed_at=now())
        )


class TestPrerequisites:
    async def test_blocked_until_every_prerequisite_is_completed(self, _db: None) -> None:
        basics = await _course("Python Basics")
        sql = await _course("SQL 101")
        advanced = await _course("Data Engineering", prerequisite_course_ids=[basics, sql])
        student = uuid.uuid4()

        with pytest.raises(service.PrerequisitesNotMetError) as exc:
            await _enroll(advanced, student)
        assert [(d.field, d.message) for d in exc.value.details] == [
            (str(basics), "Python Basics"),
            (str(sql), "SQL 101"),
        ]

        await _complete((await _enroll(basics, student)).id)
        with pytest.raises(service.PrerequisitesNotMetError) as exc:
            await _enroll(advanced, student)
        assert [d.field for d in exc.value.details] == [str(sql)]

        await _complete((await _enroll(sql, student)).id)
        enrollment = await _enroll(advanced, student)
        assert enrollment.status == EnrollmentStatus.ACTIVE

    async def test_an_active_enrollment_is_not_a_completion(self, _db: None) -> None:
        basics = await _course("Python Basics")
        advanced = await _course("Advanced", prerequisite_course_ids=[basics])
        student = uuid.uuid4()
        await _enroll(basics, student)
        with pytest.raises(service.PrerequisitesNotMetError):
            await _enroll(advanced, student)

    async def test_a_rejected_enrolment_takes_no_seat(self, _db: None) -> None:
        basics = await _course("Python Basics")
        advanced = await _course("Advanced", prerequisite_course_ids=[basics])
        with pytest.raises(service.PrerequisitesNotMetError):
            await _enroll(advanced, uuid.uuid4())
        async with postgres.database.session_scope() as session:
            cache = await session.get(CourseCache, advanced)
            assert cache is not None and cache.active_enrollments == 0

    async def test_a_snapshot_without_the_field_keeps_the_held_set(self, _db: None) -> None:
        basics = await _course("Python Basics")
        advanced = await _course("Advanced", prerequisite_course_ids=[basics])
        # An older producer omits prerequisite_course_ids (None): keep what's held.
        await apply_course_event(course_event(advanced, revision=2, title="Advanced"))
        with pytest.raises(service.PrerequisitesNotMetError):
            await _enroll(advanced, uuid.uuid4())
        # An explicit empty list clears it.
        await apply_course_event(
            course_event(advanced, revision=3, title="Advanced", prerequisite_course_ids=[])
        )
        assert (await _enroll(advanced, uuid.uuid4())).status == EnrollmentStatus.ACTIVE

    async def test_already_enrolled_wins_over_prerequisites(self, _db: None) -> None:
        basics = await _course("Python Basics")
        advanced = await _course("Advanced")
        student = uuid.uuid4()
        await _enroll(advanced, student)
        # A prerequisite added after the student enrolled doesn't evict them, and their
        # retry hears "already enrolled".
        await apply_course_event(
            course_event(advanced, revision=2, title="Advanced", prerequisite_course_ids=[basics])
        )
        with pytest.raises(service.AlreadyEnrolledError):
            await _enroll(advanced, student)
