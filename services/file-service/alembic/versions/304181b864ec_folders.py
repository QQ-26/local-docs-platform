"""Migration 4 của file-service: thêm thư mục.

Tạo bảng folders và thêm cột folder_id vào bảng documents để biết tài liệu nằm trong thư mục
nào.

Revision ID: 304181b864ec

Create Date: 2026-12-03 17:38:56.215776
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# Mã của mốc này và mã của mốc đứng ngay trước nó.
revision: str = '304181b864ec'
down_revision: Union[str, None] = '60a06d7734c8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # Cột parent_id trỏ về chính bảng này để biết thư mục cha. RESTRICT nghĩa là không cho xóa thư mục
    # cha khi còn thư mục con. nulls_not_distinct giúp chặn trùng tên cả ở thư mục gốc.
    op.create_table('folders',
    sa.Column('id', sa.BigInteger(), autoincrement=True, nullable=False),
    sa.Column('owner_id', sa.BigInteger(), nullable=False),
    sa.Column('parent_id', sa.BigInteger(), nullable=True),
    sa.Column('name', sa.String(length=100), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['parent_id'], ['files.folders.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('owner_id', 'parent_id', 'name', name='uq_folders_owner_parent_name', postgresql_nulls_not_distinct=True),
    schema='files'
    )
    op.create_index(op.f('ix_files_folders_parent_id'), 'folders', ['parent_id'], unique=False, schema='files')
    # Cột folder_id để trống nghĩa là tài liệu nằm ở thư mục gốc.
    op.add_column('documents', sa.Column('folder_id', sa.BigInteger(), nullable=True), schema='files')
    op.create_index(op.f('ix_files_documents_folder_id'), 'documents', ['folder_id'], unique=False, schema='files')
    op.create_foreign_key('fk_documents_folder_id', 'documents', 'folders', ['folder_id'], ['id'], source_schema='files', referent_schema='files', ondelete='RESTRICT')


# Lùi lại thì gỡ theo thứ tự ngược.
def downgrade() -> None:
    op.drop_constraint('fk_documents_folder_id', 'documents', schema='files', type_='foreignkey')
    op.drop_index(op.f('ix_files_documents_folder_id'), table_name='documents', schema='files')
    op.drop_column('documents', 'folder_id', schema='files')
    op.drop_index(op.f('ix_files_folders_parent_id'), table_name='folders', schema='files')
    op.drop_table('folders', schema='files')
