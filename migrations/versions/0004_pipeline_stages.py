"""Persist human-updated hiring pipeline stages for candidate/job matches."""

from alembic import op
import sqlalchemy as sa

revision = "0004_pipeline_stages"
down_revision = "0003_full_milestones"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = sa.inspect(op.get_bind())
    columns = {column["name"] for column in inspector.get_columns("candidate_matches")}
    if "stage" not in columns:
        op.add_column("candidate_matches", sa.Column("stage", sa.String(32), nullable=False, server_default="matched"))
    indexes = {item["name"] for item in sa.inspect(op.get_bind()).get_indexes("candidate_matches")}
    if "ix_candidate_matches_stage" not in indexes:
        op.create_index("ix_candidate_matches_stage", "candidate_matches", ["stage"])


def downgrade() -> None:
    indexes = {item["name"] for item in sa.inspect(op.get_bind()).get_indexes("candidate_matches")}
    if "ix_candidate_matches_stage" in indexes:
        op.drop_index("ix_candidate_matches_stage", table_name="candidate_matches")
    columns = {column["name"] for column in sa.inspect(op.get_bind()).get_columns("candidate_matches")}
    if "stage" in columns:
        op.drop_column("candidate_matches", "stage")
