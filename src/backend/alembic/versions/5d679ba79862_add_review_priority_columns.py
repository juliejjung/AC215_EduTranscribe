"""add review priority columns

Revision ID: 5d679ba79862
Revises: 457801b6bab9
Create Date: 2026-11-28 21:15:55.267842

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5d679ba79862'
down_revision: Union[str, Sequence[str], None] = '457801b6bab9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Add advisory classifier fields to OCR history."""
    op.add_column(
        "ocr_runs",
        sa.Column("priority_score", sa.Float(), nullable=True),
    )
    op.add_column(
        "ocr_runs",
        sa.Column("priority_flag", sa.Integer(), nullable=True),
    )
    op.add_column(
        "ocr_runs",
        sa.Column("priority_model_version", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    """Remove advisory classifier fields."""
    op.drop_column("ocr_runs", "priority_model_version")
    op.drop_column("ocr_runs", "priority_flag")
    op.drop_column("ocr_runs", "priority_score")
