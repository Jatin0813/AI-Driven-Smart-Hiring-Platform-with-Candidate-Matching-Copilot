"""Add mentor-guide candidate skill and numeric experience fields."""

from alembic import op
import sqlalchemy as sa

revision = "0002_candidate_skill_experience"
down_revision = "0001_candidates"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Add searchable skills and years-of-experience columns."""
    op.add_column("candidates", sa.Column("skills", sa.Text(), nullable=False, server_default=""))
    op.add_column("candidates", sa.Column("experience_years", sa.Integer(), nullable=True))


def downgrade() -> None:
    """Remove the milestone 1 extraction columns."""
    op.drop_column("candidates", "experience_years")
    op.drop_column("candidates", "skills")
