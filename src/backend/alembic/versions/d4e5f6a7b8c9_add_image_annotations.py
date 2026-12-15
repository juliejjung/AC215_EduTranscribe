"""Add persistent teacher annotations to handwriting images."""

from alembic import op
import sqlalchemy as sa

revision = "d4e5f6a7b8c9"
down_revision = "b3f1c2d4e5a6"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "image_annotations",
        sa.Column("annotation_id", sa.Text(), primary_key=True),
        sa.Column("record_id", sa.Text(), nullable=False),
        sa.Column("page_number", sa.Integer(), nullable=False),
        sa.Column("x", sa.Integer(), nullable=False),
        sa.Column("y", sa.Integer(), nullable=False),
        sa.Column("note", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.Text(),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.Column(
            "updated_at",
            sa.Text(),
            nullable=False,
            server_default=sa.text("CURRENT_TIMESTAMP"),
        ),
        sa.CheckConstraint("page_number >= 1"),
        sa.CheckConstraint("x >= 0 AND y >= 0"),
    )

    op.create_index(
        "idx_image_annotations_record_page",
        "image_annotations",
        ["record_id", "page_number"],
    )


def downgrade():
    op.drop_index(
        "idx_image_annotations_record_page",
        table_name="image_annotations",
    )
    op.drop_table("image_annotations")
