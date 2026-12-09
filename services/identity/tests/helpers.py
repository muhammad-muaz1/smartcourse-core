"""Shared test helpers. Tests build the schema with ``create_all``, not the migrations,
so the roles the migration seeds have to be seeded here too."""

from sqlalchemy import insert
from sqlalchemy.ext.asyncio import AsyncConnection

from src.modules.users.models import Role, UserRole

SEED_ROLES = [
    {"name": UserRole.STUDENT.value, "is_self_registerable": True},
    {"name": UserRole.INSTRUCTOR.value, "is_self_registerable": True},
    {"name": UserRole.ADMIN.value, "is_self_registerable": False},
]


async def seed_roles(conn: AsyncConnection) -> None:
    await conn.execute(insert(Role), SEED_ROLES)
