"""Capture application source and an optional job education requirement."""
from alembic import op
import sqlalchemy as sa

revision = "0007_hiring_analytics"
down_revision = "0006_interview_studio"
branch_labels = None
depends_on = None


def upgrade():
    inspector = sa.inspect(op.get_bind())
    for table, name, length, default in (
        ("jobs", "education_requirement", 80, ""),
        ("applications", "source", 40, "Unknown"),
    ):
        if name not in {col["name"] for col in inspector.get_columns(table)}:
            op.add_column(table, sa.Column(name, sa.String(length), nullable=False, server_default=default))


def downgrade():
    raise RuntimeError("Back up application sources and education criteria before an explicit downgrade.")
