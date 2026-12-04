"""Add password recovery and session invalidation fields."""

import sqlalchemy as sa
from alembic import op

revision = "6c7d8e9f0a1b"
down_revision = "5b6c7d8e9f0a"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    existing = {column["name"] for column in inspector.get_columns("users")}
    for column in (
        sa.Column("password_reset_digest", sa.String(64)),
        sa.Column("password_reset_expires_at", sa.DateTime(timezone=True)),
        sa.Column("password_reset_requested_at", sa.DateTime(timezone=True)),
        sa.Column("session_version", sa.String(32)),
    ):
        if column.name not in existing:
            op.add_column("users", column)
    if not any(
        constraint["column_names"] == ["password_reset_digest"]
        for constraint in inspector.get_unique_constraints("users")
    ):
        op.create_unique_constraint("uq_users_password_reset_digest", "users", ["password_reset_digest"])


def downgrade():
    op.drop_constraint("uq_users_password_reset_digest", "users", type_="unique")
    op.drop_column("users", "session_version")
    op.drop_column("users", "password_reset_requested_at")
    op.drop_column("users", "password_reset_expires_at")
    op.drop_column("users", "password_reset_digest")
