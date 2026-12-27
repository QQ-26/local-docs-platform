"""Migration 1 của auth-service: tạo bảng users.

Mỗi tệp trong thư mục versions là một lần thay đổi cấu trúc bảng, giống một mốc lịch sử. Hàm
upgrade là làm tới, hàm downgrade là lùi lại.

Revision ID: 650f5556c9e0

Create Date: 2026-11-22 12:58:45.997285
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# Mã của mốc này và mã của mốc đứng ngay trước nó. None nghĩa là không có mốc nào trước, đây là mốc
# đầu tiên.
revision: str = '650f5556c9e0'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# Tạo bảng tài khoản. nullable=False nghĩa là bắt buộc phải có giá trị. UniqueConstraint nghĩa là
# không được trùng, nên không có hai người cùng email hay cùng tên đăng nhập.
def upgrade() -> None:
    op.create_table('users',
    sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
    sa.Column('username', sa.String(length=50), nullable=False),
    sa.Column('email', sa.String(length=255), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=False),
    sa.Column('is_active', sa.Boolean(), server_default='true', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('email'),
    sa.UniqueConstraint('username'),
    schema='auth'
    )


# Lùi lại thì xóa bảng.
def downgrade() -> None:
    op.drop_table('users', schema='auth')
