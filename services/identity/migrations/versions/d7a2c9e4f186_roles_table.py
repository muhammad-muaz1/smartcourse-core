"""roles table: users.role enum -> users.role_id FK

Roles become rows, so adding one is an INSERT, not a migration. Seeds the three existing
roles, moves every user onto ``role_id`` by name, then drops the ``role`` column and the
``user_role`` enum type. Downgrade reverses it; it fails loudly if a user holds a role
the old enum can't represent (one added after this migration), rather than dropping it.

Revision ID: d7a2c9e4f186
Revises: c4d1e7a90b52
Create Date: 2026-12-09 10:00:00.000000

"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision: str = "d7a2c9e4f186"
down_revision: Union[str, Sequence[str], None] = "c4d1e7a90b52"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

# Frozen here on purpose: a migration must not import application code.
SEED_ROLES = [
    ("student", "Enrols in and completes courses.", True),
    ("instructor", "Creates and publishes courses.", True),
    ("admin", "Manages the platform. Granted only by make create-admin.", False),
]
LEGACY_ROLES = ("student", "instructor", "admin")


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table(
        "roles",
        sa.Column("name", sa.String(length=32), nullable=False),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column(
            "is_self_registerable", sa.Boolean(), server_default=sa.false(), nullable=False
        ),
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_roles")),
        sa.UniqueConstraint("name", name=op.f("uq_roles_name")),
    )
    roles = sa.table(
        "roles",
        sa.column("id", sa.Uuid()),
        sa.column("name", sa.String()),
        sa.column("description", sa.Text()),
        sa.column("is_self_registerable", sa.Boolean()),
        sa.column("created_at", sa.DateTime(timezone=True)),
        sa.column("updated_at", sa.DateTime(timezone=True)),
    )
    for name, description, self_registerable in SEED_ROLES:
        op.execute(
            roles.insert().values(
                id=sa.func.gen_random_uuid(),
                name=name,
                description=description,
                is_self_registerable=self_registerable,
                created_at=sa.func.now(),
                updated_at=sa.func.now(),
            )
        )

    op.add_column("users", sa.Column("role_id", sa.Uuid(), nullable=True))
    op.execute("UPDATE users SET role_id = r.id FROM roles AS r WHERE r.name = users.role::text")
    op.alter_column("users", "role_id", nullable=False)
    op.create_index(op.f("ix_users_role_id"), "users", ["role_id"], unique=False)
    op.create_foreign_key(
        op.f("fk_users_role_id_roles"), "users", "roles", ["role_id"], ["id"], ondelete="RESTRICT"
    )
    op.drop_column("users", "role")
    sa.Enum(name="user_role").drop(op.get_bind(), checkfirst=True)


def downgrade() -> None:
    """Downgrade schema."""
    legacy = sa.Enum(*LEGACY_ROLES, name="user_role")
    legacy.create(op.get_bind(), checkfirst=True)
    op.add_column("users", sa.Column("role", legacy, nullable=True))
    # A role outside the old enum makes this cast fail — deliberately: losing it silently
    # would turn someone's account into the wrong role.
    op.execute(
        "UPDATE users SET role = r.name::user_role FROM roles AS r WHERE r.id = users.role_id"
    )
    op.alter_column("users", "role", nullable=False)
    op.drop_constraint(op.f("fk_users_role_id_roles"), "users", type_="foreignkey")
    op.drop_index(op.f("ix_users_role_id"), table_name="users")
    op.drop_column("users", "role_id")
    op.drop_table("roles")
