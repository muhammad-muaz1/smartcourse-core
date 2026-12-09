"""SQLAlchemy models for the system-of-record user account and its role.

Roles are rows, not a Postgres enum: adding a role is an ``INSERT`` into ``roles``, not a
migration. A user still has exactly one role (``users.role_id``, NOT NULL, FK) — the
brief's three flat roles, not a permission matrix — and the JWT, the
``user.registered.v1`` event and every other service keep seeing the role's *name* as a
plain string, so this table is identity's private detail.

``roles.is_self_registerable`` is the data-driven version of "POST /auth/register can
create a student or an instructor, never an admin": the registration path accepts only
roles with it set, so a new self-service role needs no code change to be registerable.
"""

import uuid
from enum import StrEnum

from sqlalchemy import Boolean, ForeignKey, String, Text, false
from sqlalchemy.orm import Mapped, mapped_column, relationship

from src.db.base import Base, TimestampMixin, UUIDMixin


class UserRole(StrEnum):
    """Names of the roles the code itself refers to (seeded by the migration). Not an
    exhaustive list — ``roles`` may hold more; compare a user's role to these as a
    string."""

    STUDENT = "student"
    INSTRUCTOR = "instructor"
    ADMIN = "admin"


class Role(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "roles"

    # The identifier everything outside identity sees (JWT "role" claim, events).
    # Lowercase by convention; unique so a name resolves to exactly one row.
    name: Mapped[str] = mapped_column(String(32), unique=True)
    description: Mapped[str | None] = mapped_column(Text, default=None)
    is_self_registerable: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false()
    )


class User(Base, UUIDMixin, TimestampMixin):
    __tablename__ = "users"

    email: Mapped[str] = mapped_column(String(255), unique=True, index=True)
    hashed_password: Mapped[str] = mapped_column(String(255))
    full_name: Mapped[str] = mapped_column(String(255))
    # RESTRICT: a role still held by a user can't be deleted out from under them.
    role_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("roles.id", ondelete="RESTRICT"), index=True
    )
    # Eager (joined): every read of a user needs its role name — for the token, the
    # response, the event — and async sessions can't lazy-load on attribute access.
    role_ref: Mapped[Role] = relationship(lazy="joined", innerjoin=True)
    is_active: Mapped[bool] = mapped_column(default=True)

    @property
    def role(self) -> str:
        """The role's name — what the JWT, responses and events carry."""
        return self.role_ref.name
