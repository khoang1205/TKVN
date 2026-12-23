"""Lưu mã gửi thư GM để yêu cầu gửi lại không tạo thêm thư."""

import sqlalchemy as sa
from alembic import op

revision = "0151"
down_revision = "0150"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "gm_mail_receipts",
        sa.Column("request_id", sa.String(32), primary_key=True),
        sa.Column("signature", sa.String(64), nullable=False),
        sa.Column("mail_id", sa.Integer(), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("gm_mail_receipts")
