"""Add accounts and persisted workflows for milestones 1–4."""

from alembic import op
import sqlalchemy as sa

from app import models  # noqa: F401 - load the metadata for the new milestone tables
from app.core.database import Base

revision = "0003_full_milestones"
down_revision = "0002_candidate_skill_experience"
branch_labels = None
depends_on = None

NEW_TABLES = [
    "ats_sync_events", "approvals", "voice_screenings", "interview_results",
    "interview_sessions", "interview_questions", "skill_gap_reports",
    "candidate_matches", "jobs", "auth_sessions", "users",
]


def upgrade() -> None:
    bind = op.get_bind()
    # Create new tables from the current models; this leaves existing candidate rows intact.
    Base.metadata.create_all(bind=bind, checkfirst=True)
    inspector = sa.inspect(bind)
    columns = {column["name"] for column in inspector.get_columns("candidates")}
    # SQLite needs one table rebuild for both foreign keys. PostgreSQL emits
    # ordinary ALTER statements. Check the keys independently so a partially
    # applied SQLite upgrade can resume after the old ADD CONSTRAINT failure.
    user_keys = {
        tuple(key["constrained_columns"]) for key in inspector.get_foreign_keys("candidates")
        if key["referred_table"] == "users"
    }
    with op.batch_alter_table("candidates") as batch:
        for name in ("owner_user_id", "reviewed_by"):
            if name not in columns:
                batch.add_column(sa.Column(name, sa.Integer(), nullable=True))
            if (name,) not in user_keys:
                batch.create_foreign_key(
                    f"fk_candidates_{name}_users", "users", [name], ["user_id"], ondelete="SET NULL",
                )
    if "review_status" not in columns:
        op.add_column("candidates", sa.Column("review_status", sa.String(32), nullable=False, server_default="pending_review"))
    if "review_notes" not in columns:
        op.add_column("candidates", sa.Column("review_notes", sa.Text(), nullable=False, server_default=""))
    if "reviewed_at" not in columns:
        op.add_column("candidates", sa.Column("reviewed_at", sa.DateTime(timezone=True), nullable=True))
    indexes = {item["name"] for item in sa.inspect(bind).get_indexes("candidates")}
    if "ix_candidates_owner_user_id" not in indexes:
        op.create_index("ix_candidates_owner_user_id", "candidates", ["owner_user_id"])
    if "ix_candidates_review_status" not in indexes:
        op.create_index("ix_candidates_review_status", "candidates", ["review_status"])


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    candidate_columns = {column["name"] for column in inspector.get_columns("candidates")}
    candidate_indexes = {item["name"] for item in inspector.get_indexes("candidates")}
    for index_name in ("ix_candidates_review_status", "ix_candidates_owner_user_id"):
        if index_name in candidate_indexes:
            op.drop_index(index_name, table_name="candidates")
    if "reviewed_by" in candidate_columns and bind.dialect.name != "sqlite":
        op.drop_constraint("fk_candidates_reviewed_by_users", "candidates", type_="foreignkey")
    for name in ("reviewed_at", "review_notes", "reviewed_by", "review_status"):
        if name in candidate_columns:
            op.drop_column("candidates", name)
    if "owner_user_id" in candidate_columns:
        if bind.dialect.name != "sqlite":
            op.drop_constraint("fk_candidates_owner_user_id_users", "candidates", type_="foreignkey")
        op.drop_column("candidates", "owner_user_id")
    for table_name in NEW_TABLES:
        if table_name in set(sa.inspect(bind).get_table_names()):
            op.drop_table(table_name)
