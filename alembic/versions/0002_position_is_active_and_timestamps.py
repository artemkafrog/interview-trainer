"""position is_active and timestamps

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-03 12:58:05.078287
"""
import sqlalchemy as sa
from alembic import op


revision = '0002'
down_revision = '0001'
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column('positions', sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False))
    # Add as nullable, backfill existing rows, then enforce NOT NULL.
    op.add_column('submissions', sa.Column('updated_at', sa.DateTime(timezone=True), nullable=True))
    op.execute("UPDATE submissions SET updated_at = created_at")
    op.alter_column('submissions', 'updated_at', nullable=False)
    op.create_index(op.f('ix_submissions_author_id'), 'submissions', ['author_id'], unique=False)
    op.create_index(op.f('ix_tasks_author_id'), 'tasks', ['author_id'], unique=False)
    op.create_index(op.f('ix_tasks_created_at'), 'tasks', ['created_at'], unique=False)


def downgrade() -> None:
    op.drop_index(op.f('ix_tasks_created_at'), table_name='tasks')
    op.drop_index(op.f('ix_tasks_author_id'), table_name='tasks')
    op.drop_index(op.f('ix_submissions_author_id'), table_name='submissions')
    op.drop_column('submissions', 'updated_at')
    op.drop_column('positions', 'is_active')
