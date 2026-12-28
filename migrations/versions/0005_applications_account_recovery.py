"""Add candidate applications and configurable email verification/recovery records."""

from alembic import op
import sqlalchemy as sa

from app import models  # noqa: F401
from app.core.database import Base

revision = "0005_applications_account_recovery"
down_revision = "0004_pipeline_stages"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    # This legacy revision identifier is longer than Alembic's default VARCHAR(32).
    # Widen the version field before Alembic writes the revision on PostgreSQL.
    if bind.dialect.name == "postgresql":
        op.alter_column("alembic_version", "version_num", type_=sa.String(128))
    Base.metadata.create_all(bind=bind, checkfirst=True)
    tables = set(sa.inspect(bind).get_table_names())
    if "users" in tables:
        columns = {column["name"] for column in sa.inspect(bind).get_columns("users")}
        if "email_verified" not in columns:
            op.add_column("users", sa.Column("email_verified", sa.Boolean(), nullable=False, server_default=sa.true()))


def downgrade() -> None:
    bind = op.get_bind()
    tables = set(sa.inspect(bind).get_table_names())
    for table in ("applications", "email_tokens"):
        if table in tables:
            op.drop_table(table)
    if "users" in set(sa.inspect(bind).get_table_names()):
        columns = {column["name"] for column in sa.inspect(bind).get_columns("users")}
        if "email_verified" in columns:
            op.drop_column("users", "email_verified")
