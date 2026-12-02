"""Add uploaded_documents for scans teachers upload from the app."""
from alembic import op
import sqlalchemy as sa

revision = 'b3f1c2d4e5a6'
down_revision = '8c21d9a40001'
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('uploaded_documents',
        sa.Column('record_id', sa.Text(), primary_key=True),
        sa.Column('student_id', sa.Text(), nullable=False),
        sa.Column('instrument', sa.Text(), nullable=False),
        sa.Column('page_paths', sa.Text(), nullable=False),
        sa.Column('filename', sa.Text()),
        sa.Column('file_type', sa.Text(), nullable=False),
        sa.Column('source_sha256', sa.Text(), nullable=False),
        sa.Column('forced', sa.Integer(), nullable=False, server_default=sa.text('0')),
        sa.Column('upload_checks_json', sa.Text(), nullable=False),
        sa.Column('created_at', sa.Text(), nullable=False,
                  server_default=sa.text('CURRENT_TIMESTAMP')))
    op.create_index('idx_uploaded_documents_created', 'uploaded_documents', ['created_at'])


def downgrade():
    op.drop_index('idx_uploaded_documents_created', table_name='uploaded_documents')
    op.drop_table('uploaded_documents')
