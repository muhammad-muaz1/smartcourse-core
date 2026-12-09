"""User lookups and creation. Used by this module's own future routes and, today, by
the auth module — a deliberate exception to "modules never import another module's
model/service": auth cannot authenticate without the account it's authenticating
against. See docs/adr/0008.

Every function takes the session as its first argument rather than fetching one, so the
same function is callable from a route, a task, or a consumer unchanged.
"""

import uuid

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from platform_core.exceptions import FieldError, ValidationError
from src.modules.users.events import record_user_registered
from src.modules.users.models import Role, User


class UnknownRoleError(ValidationError):
    code = "UNKNOWN_ROLE"
    message = "Unknown role"


class RoleNotSelfRegisterableError(ValidationError):
    code = "ROLE_NOT_SELF_REGISTERABLE"
    message = "This role can't be chosen at registration"


async def get_by_email(session: AsyncSession, email: str) -> User | None:
    result = await session.execute(select(User).where(User.email == email))
    return result.scalar_one_or_none()


async def get_by_id(session: AsyncSession, user_id: uuid.UUID) -> User | None:
    return await session.get(User, user_id)


async def get_role_by_name(session: AsyncSession, name: str) -> Role | None:
    result = await session.execute(select(Role).where(Role.name == name))
    return result.scalar_one_or_none()


async def resolve_role(session: AsyncSession, name: str, *, self_registration: bool) -> Role:
    """The role row for ``name``. ``self_registration`` additionally requires the role to
    be one a registration payload may request (``roles.is_self_registerable``)."""
    role = await get_role_by_name(session, name)
    if role is None:
        raise UnknownRoleError(details=[FieldError(field="role", message=f"No role {name!r}.")])
    if self_registration and not role.is_self_registerable:
        raise RoleNotSelfRegisterableError(
            details=[FieldError(field="role", message=f"{name!r} can't be self-assigned.")]
        )
    return role


async def create_user(
    session: AsyncSession, *, email: str, hashed_password: str, full_name: str, role: str
) -> User:
    """Every account — self-registered or created by ``create_admin`` — is announced as
    ``user.registered.v1`` in the same transaction, so no consumer misses one.

    ``role`` is a role name; it must exist. Whether the *caller* may grant it is the
    caller's check (``resolve_role(..., self_registration=True)`` for registration)."""
    role_row = await resolve_role(session, role, self_registration=False)
    user = User(
        email=email, hashed_password=hashed_password, full_name=full_name, role_ref=role_row
    )
    session.add(user)
    await session.flush()
    record_user_registered(session, user)
    return user
