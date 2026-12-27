"""Migration 1 của file-service: tạo bảng documents lưu thông tin tài liệu.

Hàm upgrade là làm tới, hàm downgrade là lùi lại.

Revision ID: d676f41a643b

Create Date: 2026-11-29 07:47:46.494899
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# Mã của mốc này. down_revision là None vì đây là mốc đầu tiên.
revision: str = 'd676f41a643b'
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Bảng chỉ lưu thông tin về tệp. Nội dung tệp nằm trong kho MinIO, cột object_key cho biết tìm ở
    # đâu.
    op.create_table('documents',
    sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
    sa.Column('owner_id', sa.BigInteger(), nullable=False),
    sa.Column('original_name', sa.String(length=255), nullable=False),
    sa.Column('object_key', sa.String(length=512), nullable=False),
    sa.Column('size_bytes', sa.BigInteger(), nullable=False),
    sa.Column('content_type', sa.String(length=127), nullable=False),
    sa.Column('checksum_sha256', sa.CHAR(length=64), nullable=True),
    sa.Column('status', sa.String(length=16), server_default='uploading', nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('object_key'),
    schema='files'
    )
    # Mục lục giúp lấy nhanh tài liệu của một người theo thứ tự ngày tải lên.
    op.create_index('ix_documents_owner_created', 'documents', ['owner_id', 'created_at'], unique=False, schema='files')


# Lùi lại thì gỡ mục lục và xóa bảng.
def downgrade() -> None:
    op.drop_index('ix_documents_owner_created', table_name='documents', schema='files')
    op.drop_table('documents', schema='files')
