"""Migration 2 của auth-service: thêm phần xác nhận email và quên mật khẩu.

Tạo bảng tokens để lưu mã dùng một lần gửi qua email, và thêm cột email_verified vào bảng
users.

Revision ID: a2d6d7d6d8b4

Create Date: 2026-11-29 08:33:24.753026
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# Mã của mốc này và mã của mốc đứng ngay trước nó.
revision: str = 'a2d6d7d6d8b4'
down_revision: Union[str, None] = '650f5556c9e0'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Bảng mã dùng một lần. Cột user_id là khóa ngoại trỏ tới bảng users. CASCADE nghĩa là xóa tài
    # khoản thì các mã của tài khoản đó bị xóa theo.
    op.create_table('tokens',
    sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('purpose', sa.String(length=16), nullable=False),
    sa.Column('token_hash', sa.CHAR(length=64), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['user_id'], ['auth.users.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('token_hash'),
    schema='auth'
    )
    # Mục lục giúp tìm nhanh các mã của một người.
    op.create_index(op.f('ix_auth_tokens_user_id'), 'tokens', ['user_id'], unique=False, schema='auth')
    # Đoạn này sửa tay. Tài khoản có từ trước khi có chức năng xác nhận email được coi là đã xác nhận,
    # để không ai bị khóa ngoài. Cách làm: thêm cột với giá trị mặc định true cho các dòng cũ, rồi đổi
    # mặc định thành false cho người đăng ký sau này.
    op.add_column('users', sa.Column('email_verified', sa.Boolean(), server_default=sa.text('true'), nullable=False),
                  schema='auth')
    op.alter_column('users', 'email_verified', server_default=sa.text('false'), schema='auth')


# Lùi lại thì gỡ cột, gỡ mục lục và xóa bảng.
def downgrade() -> None:
    op.drop_column('users', 'email_verified', schema='auth')
    op.drop_index(op.f('ix_auth_tokens_user_id'), table_name='tokens', schema='auth')
    op.drop_table('tokens', schema='auth')
