"""Initial schema, created from the models as they stand at this revision.

Later schema changes must be written as explicit migrations (alembic revision --autogenerate).

Revision ID: 0001
"""
from alembic import op

from app.database.models import Base

revision = "0001"
down_revision = None


def upgrade() -> None:
    Base.metadata.create_all(bind=op.get_bind())


def downgrade() -> None:
    Base.metadata.drop_all(bind=op.get_bind())
