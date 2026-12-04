"""Requires Docker (testcontainers spins up a real Postgres)."""

import uuid

import pytest
from sqlalchemy import select

from platform_core.exceptions import ForbiddenError
from src.db import postgres
from src.db.outbox import OutboxMessage
from src.modules.courses.service import courses, prerequisites, structure
from src.modules.courses.service.courses import CourseNotEditableError
from src.modules.courses.service.prerequisites import (
    InvalidPrerequisiteError,
    PrerequisiteCycleError,
)
from tests.courses.helpers import INSTRUCTOR, make_course


async def _set(course_id: uuid.UUID, owner: uuid.UUID, ids: list[uuid.UUID]) -> list[uuid.UUID]:
    async with postgres.database.session_scope() as session:
        rows = await prerequisites.replace_prerequisites(
            session, course_id, current_user_id=owner, role=INSTRUCTOR, prerequisite_course_ids=ids
        )
        return [r.id for r in rows]


async def _latest_snapshot(course_id: uuid.UUID) -> dict[str, object]:
    """The newest course.*.v1 snapshot for the course (by revision — rows written in
    one transaction can share a timestamp)."""
    async with postgres.database.session_scope() as session:
        payloads = (
            await session.execute(
                select(OutboxMessage.payload).where(OutboxMessage.aggregate_id == course_id)
            )
        ).scalars()
        snapshots = [p["course"] for p in payloads if "course" in p]
        latest: dict[str, object] = max(snapshots, key=lambda s: s["revision"])
        return latest


async def _courses(owner: uuid.UUID, n: int) -> list[uuid.UUID]:
    async with postgres.database.session_scope() as session:
        return [(await make_course(session, owner)).id for _ in range(n)]


class TestReplacePrerequisites:
    async def test_set_is_stored_listed_and_published_in_the_snapshot(self, _db: None) -> None:
        owner = uuid.uuid4()
        target, a, b = await _courses(owner, 3)

        assert set(await _set(target, owner, [a, b, a])) == {a, b}  # duplicates collapse

        async with postgres.database.session_scope() as session:
            listed = {c.id for c in await prerequisites.list_prerequisites(session, target)}
            detail = await structure.get_course_detail(session, target)
        assert listed == {a, b}
        assert {p.id for p in detail.prerequisites} == {a, b}
        snapshot = await _latest_snapshot(target)
        assert set(snapshot["prerequisite_course_ids"]) == {str(a), str(b)}  # type: ignore[arg-type]

        await _set(target, owner, [])
        assert (await _latest_snapshot(target))["prerequisite_course_ids"] == []

    async def test_unchanged_set_emits_nothing(self, _db: None) -> None:
        owner = uuid.uuid4()
        target, a = await _courses(owner, 2)
        await _set(target, owner, [a])
        revision = (await _latest_snapshot(target))["revision"]
        await _set(target, owner, [a])
        assert (await _latest_snapshot(target))["revision"] == revision

    async def test_self_missing_and_archived_are_rejected(self, _db: None) -> None:
        owner = uuid.uuid4()
        target, archived = await _courses(owner, 2)
        async with postgres.database.session_scope() as session:
            await courses.archive_course(session, archived, current_user_id=owner, role=INSTRUCTOR)

        with pytest.raises(InvalidPrerequisiteError):
            await _set(target, owner, [target])
        with pytest.raises(InvalidPrerequisiteError) as exc:
            await _set(target, owner, [uuid.uuid4(), archived])
        assert len(exc.value.details) == 2

    async def test_cycles_are_rejected(self, _db: None) -> None:
        owner = uuid.uuid4()
        a, b, c = await _courses(owner, 3)
        await _set(b, owner, [a])  # b requires a
        await _set(c, owner, [b])  # c requires b
        with pytest.raises(PrerequisiteCycleError):
            await _set(a, owner, [c])  # a requires c → a→c→b→a

    async def test_only_the_owner_or_an_admin(self, _db: None) -> None:
        owner = uuid.uuid4()
        target, a = await _courses(owner, 2)
        with pytest.raises(ForbiddenError):
            await _set(target, uuid.uuid4(), [a])
        async with postgres.database.session_scope() as session:
            await prerequisites.replace_prerequisites(
                session,
                target,
                current_user_id=uuid.uuid4(),
                role="admin",
                prerequisite_course_ids=[a],
            )

    async def test_archived_course_is_read_only(self, _db: None) -> None:
        owner = uuid.uuid4()
        target, a = await _courses(owner, 2)
        async with postgres.database.session_scope() as session:
            await courses.archive_course(session, target, current_user_id=owner, role=INSTRUCTOR)
        with pytest.raises(CourseNotEditableError):
            await _set(target, owner, [a])


class TestArchiveDetachesDependents:
    async def test_archiving_a_prerequisite_frees_its_dependents(self, _db: None) -> None:
        owner = uuid.uuid4()
        dependent, prereq, other = await _courses(owner, 3)
        await _set(dependent, owner, [prereq, other])

        async with postgres.database.session_scope() as session:
            await courses.archive_course(session, prereq, current_user_id=owner, role=INSTRUCTOR)

        async with postgres.database.session_scope() as session:
            remaining = [c.id for c in await prerequisites.list_prerequisites(session, dependent)]
        assert remaining == [other]
        assert (await _latest_snapshot(dependent))["prerequisite_course_ids"] == [str(other)]
