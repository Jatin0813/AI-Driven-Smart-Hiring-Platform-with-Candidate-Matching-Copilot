"""Create the milestone 1 candidate table."""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = "0001_candidates"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create candidates."""
    op.create_table(
        "candidates",
        sa.Column("candidate_id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=200), nullable=False, server_default=""),
        sa.Column("email", sa.String(length=320), nullable=False, server_default=""),
        sa.Column("phone", sa.String(length=60), nullable=False, server_default=""),
        sa.Column("education", sa.Text(), nullable=False, server_default=""),
        sa.Column("experience", sa.Text(), nullable=False, server_default=""),
        sa.Column("resume_path", sa.String(length=1024), nullable=False),
        sa.Column("profile_json", postgresql.JSONB(astext_type=sa.Text()), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
    )
    op.create_index("ix_candidates_candidate_id", "candidates", ["candidate_id"])


def downgrade() -> None:
    """Drop candidates."""
    op.drop_index("ix_candidates_candidate_id", table_name="candidates")
    op.drop_table("candidates")
