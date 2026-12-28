"""Durable interview evidence, immutable reports, ATS identities and export outbox."""
from alembic import op
from app.core.database import Base
from app import models  # noqa: F401
from db import models as ats_models  # noqa: F401
from interview import models as interview_models  # noqa: F401

revision = "0006_interview_studio"
down_revision = "0005_applications_account_recovery"
branch_labels = None
depends_on = None


def upgrade():
    Base.metadata.create_all(bind=op.get_bind(), checkfirst=True)


def downgrade():
    # Refuse implicit deletion of saved interview evidence and delivery history.
    raise RuntimeError("Back up the database and explicitly review M3 data retention before downgrade.")
