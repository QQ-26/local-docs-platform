"""Migration 2 của file-service: thêm chức năng chia sẻ tài liệu.

Bảng shares lưu các đường dẫn chia sẻ. Bảng share_recipients lưu ai đã mở đường dẫn nào.

Revision ID: 7c1e5b9a2f40

Create Date: 2026-12-03 10:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# Mã của mốc này và mã của mốc đứng ngay trước nó.
revision: str = '7c1e5b9a2f40'
down_revision: Union[str, None] = 'd676f41a643b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Đường dẫn chia sẻ. CASCADE nghĩa là xóa tài liệu thì các đường dẫn của nó bị xóa theo.
    op.create_table('shares',
    sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
    sa.Column('document_id', sa.BigInteger(), nullable=False),
    sa.Column('owner_username', sa.String(length=50), nullable=False),
    sa.Column('token_hash', sa.CHAR(length=64), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['document_id'], ['files.documents.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('token_hash'),
    schema='files'
    )
    op.create_index(op.f('ix_files_shares_document_id'), 'shares', ['document_id'], unique=False, schema='files')
    # Người nhận. Khóa chính gồm hai cột, nên một người mở cùng đường dẫn nhiều lần cũng chỉ có một
    # dòng.
    op.create_table('share_recipients',
    sa.Column('share_id', sa.BigInteger(), nullable=False),
    sa.Column('recipient_id', sa.BigInteger(), nullable=False),
    sa.Column('received_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['share_id'], ['files.shares.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('share_id', 'recipient_id'),
    schema='files'
    )
    op.create_index(op.f('ix_files_share_recipients_recipient_id'), 'share_recipients', ['recipient_id'], unique=False, schema='files')


# Lùi lại thì xóa theo thứ tự ngược, bảng con trước, bảng cha sau.
def downgrade() -> None:
    op.drop_index(op.f('ix_files_share_recipients_recipient_id'), table_name='share_recipients', schema='files')
    op.drop_table('share_recipients', schema='files')
    op.drop_index(op.f('ix_files_shares_document_id'), table_name='shares', schema='files')
    op.drop_table('shares', schema='files')
