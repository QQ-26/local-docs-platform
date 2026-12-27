"""Migration 3 của file-service: thêm hai cột phục vụ tìm kiếm và lọc.

Cột name_search là tên tệp đã bỏ dấu và viết thường. Cột category là nhóm loại tệp.

Revision ID: 60a06d7734c8

Create Date: 2026-12-03 18:00:00.000000
"""
import os
import re
import unicodedata
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# Mã của mốc này và mã của mốc đứng ngay trước nó.
revision: str = '60a06d7734c8'
down_revision: Union[str, None] = '7c1e5b9a2f40'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# Phần dưới chép lại từ app/search.py chứ không import. Migration là ảnh chụp tại một thời điểm, sau
# này search.py có thay đổi thì mốc cũ vẫn phải cho kết quả như lúc viết.
_CATEGORIES = {
    "pdf": {".pdf"}, "word": {".doc", ".docx"}, "excel": {".xls", ".xlsx", ".csv"},
    "powerpoint": {".ppt", ".pptx"}, "image": {".png", ".jpg", ".jpeg"},
}


# Từ đuôi tệp suy ra nhóm, ví dụ .docx là word.
def _category(name: str) -> str:
    ext = os.path.splitext(name)[1].lower()
    return next((k for k, exts in _CATEGORIES.items() if ext in exts), "other")


# Bỏ dấu tiếng Việt và viết thường.
def _normalize(text: str) -> str:
    text = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return re.sub(r"[\s._-]+", " ", text.lower()).strip()


# Thêm hai cột mới.
def upgrade() -> None:
    op.add_column('documents', sa.Column('name_search', sa.String(length=255), server_default='', nullable=False), schema='files')
    op.add_column('documents', sa.Column('category', sa.String(length=16), server_default='other', nullable=False), schema='files')

    # Đoạn này tự viết thêm: điền giá trị cho các tài liệu đã có từ trước. Thiếu bước này thì tìm kiếm
    # không ra các tệp cũ.
    conn = op.get_bind()
    rows = conn.execute(sa.text("SELECT id, original_name FROM files.documents")).all()
    for doc_id, name in rows:
        conn.execute(
            sa.text("UPDATE files.documents SET name_search = :s, category = :c WHERE id = :id"),
            {"s": _normalize(name), "c": _category(name), "id": doc_id},
        )


# Lùi lại thì bỏ hai cột.
def downgrade() -> None:
    op.drop_column('documents', 'category', schema='files')
    op.drop_column('documents', 'name_search', schema='files')
