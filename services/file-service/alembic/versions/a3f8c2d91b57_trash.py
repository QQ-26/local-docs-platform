"""Migration 5 của file-service: thêm thùng rác.

Thêm cột deleted_at vào bảng documents để biết tài liệu bị chuyển vào thùng rác lúc nào.

Revision ID: a3f8c2d91b57

Create Date: 2026-12-26 17:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# Mã của mốc này và mã của mốc đứng ngay trước nó.
revision: str = 'a3f8c2d91b57'
down_revision: Union[str, None] = '304181b864ec'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Để trống nghĩa là tài liệu chưa bị xóa, nên các tài liệu cũ không phải sửa gì.
    op.add_column('documents', sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True), schema='files')


# Lùi lại thì đưa tài liệu trong thùng rác về danh sách trước, vì bản cũ không biết trạng thái trashed.
def downgrade() -> None:
    op.execute("UPDATE files.documents SET status = 'ready' WHERE status = 'trashed'")
    op.drop_column('documents', 'deleted_at', schema='files')
