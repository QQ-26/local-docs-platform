"""Migration 7 của file-service: ngừng chia sẻ với từng người nhận.

Bảng người nhận có thêm tên tài khoản để chủ biết ai đang xem, và thời điểm bị ngừng chia sẻ.

Revision ID: e8b41f6d9c73

Create Date: 2026-12-26 19:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# Mã của mốc này và mã của mốc đứng ngay trước nó.
revision: str = 'e8b41f6d9c73'
down_revision: Union[str, None] = 'c5d0e7a46f28'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('share_recipients', sa.Column('recipient_username', sa.String(length=50), nullable=True), schema='files')
    op.add_column('share_recipients', sa.Column('blocked_at', sa.DateTime(timezone=True), nullable=True), schema='files')
    # Người nhận từ trước chưa có tên trong bảng, tạm ghi theo mã số. Họ mở lại đường dẫn thì tên đúng được
    # ghi vào.
    op.execute("UPDATE files.share_recipients SET recipient_username = 'user' || recipient_id")
    op.alter_column('share_recipients', 'recipient_username', existing_type=sa.String(length=50), nullable=False, schema='files')


# Lùi lại thì xóa hẳn những người đã bị ngừng chia sẻ, nếu không họ sẽ tự nhiên xem lại được.
def downgrade() -> None:
    op.execute("DELETE FROM files.share_recipients WHERE blocked_at IS NOT NULL")
    op.drop_column('share_recipients', 'blocked_at', schema='files')
    op.drop_column('share_recipients', 'recipient_username', schema='files')
