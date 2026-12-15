"""Add run-bound V5 priority provenance and document chat after priority columns."""
from alembic import op
import sqlalchemy as sa

revision = '8c21d9a40001'
down_revision = '5d679ba79862'
branch_labels = None
depends_on = None


def upgrade():
    op.add_column('ocr_runs', sa.Column('priority_assessment_json', sa.Text(), nullable=True))
    # Existing runs/priority values stay intact; no uncertainty metadata is guessed.
    op.add_column('submissions', sa.Column('current_ocr_run_id', sa.Text(), nullable=True))
    op.create_table('document_conversations',
        sa.Column('conversation_id', sa.Text(), primary_key=True),
        sa.Column('record_id', sa.Text(), nullable=False),
        sa.Column('created_at', sa.Text(), nullable=False),
        sa.Column('context_json', sa.Text(), nullable=False),
        sa.Column('pending_request', sa.Text()), sa.Column('lease_until', sa.Text()),
        sa.Column('next_sequence', sa.Integer(), nullable=False))
    op.create_table('document_chat_turns',
        sa.Column('conversation_id', sa.Text(), nullable=False),
        sa.Column('request_id', sa.Text(), nullable=False),
        sa.Column('sequence', sa.Integer(), nullable=False),
        sa.Column('user_text', sa.Text(), nullable=False), sa.Column('assistant_text', sa.Text()),
        sa.Column('status', sa.Text(), nullable=False), sa.Column('model', sa.Text()),
        sa.Column('prompt_version', sa.Text()), sa.Column('input_sha256', sa.Text()),
        sa.Column('created_at', sa.Text(), nullable=False),
        sa.UniqueConstraint('conversation_id', 'request_id'),
        sa.UniqueConstraint('conversation_id', 'sequence'),
        sa.CheckConstraint("status IN ('pending','completed','failed')"))


def downgrade():
    op.drop_table('document_chat_turns')
    op.drop_table('document_conversations')
    op.drop_column('submissions', 'current_ocr_run_id')
    op.drop_column('ocr_runs', 'priority_assessment_json')
