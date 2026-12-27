"""Migration 6 của file-service: chia sẻ cả thư mục.

Một đường dẫn trong bảng shares giờ trỏ tới một tài liệu hoặc một thư mục.

Revision ID: c5d0e7a46f28

Create Date: 2026-12-26 18:00:00.000000
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# Mã của mốc này và mã của mốc đứng ngay trước nó.
revision: str = 'c5d0e7a46f28'
down_revision: Union[str, None] = 'a3f8c2d91b57'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('shares', sa.Column('folder_id', sa.BigInteger(), nullable=True), schema='files')
    op.create_index(op.f('ix_files_shares_folder_id'), 'shares', ['folder_id'], unique=False, schema='files')
    # CASCADE nghĩa là xóa thư mục thì các đường dẫn của nó bị xóa theo.
    op.create_foreign_key('fk_shares_folder_id', 'shares', 'folders', ['folder_id'], ['id'], source_schema='files', referent_schema='files', ondelete='CASCADE')
    # Cho phép để trống document_id, nhưng bắt buộc mỗi đường dẫn có đúng một trong hai cột.
    op.alter_column('shares', 'document_id', existing_type=sa.BigInteger(), nullable=True, schema='files')
    op.create_check_constraint('ck_shares_one_target', 'shares', 'num_nonnulls(document_id, folder_id) = 1', schema='files')


# Lùi lại thì bỏ các đường dẫn chia sẻ thư mục, vì bản cũ không hiểu loại này.
def downgrade() -> None:
    op.execute("DELETE FROM files.shares WHERE folder_id IS NOT NULL")
    op.drop_constraint('ck_shares_one_target', 'shares', schema='files', type_='check')
    op.alter_column('shares', 'document_id', existing_type=sa.BigInteger(), nullable=False, schema='files')
    op.drop_constraint('fk_shares_folder_id', 'shares', schema='files', type_='foreignkey')
    op.drop_index(op.f('ix_files_shares_folder_id'), table_name='shares', schema='files')
    op.drop_column('shares', 'folder_id', schema='files')
