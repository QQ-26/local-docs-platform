"""Tìm kiếm không dấu và phân nhóm loại tệp.

Ý tưởng: lưu sẵn một bản tên đã bỏ dấu. Khi người dùng gõ từ khóa, ta cũng bỏ dấu từ khóa rồi
so hai bên. Vì vậy gõ bao cao vẫn ra Báo cáo.pdf.
"""

import re
import unicodedata
from typing import Literal

# Mỗi nhóm gồm những đuôi tệp nào. Danh sách này phải khớp với ALLOWED_EXTENSIONS trong
# routers/files.py.
CATEGORIES: dict[str, set[str]] = {
    "pdf": {".pdf"},
    "word": {".doc", ".docx"},
    "excel": {".xls", ".xlsx", ".csv"},
    "powerpoint": {".ppt", ".pptx"},
    "image": {".png", ".jpg", ".jpeg"},
    "other": {".txt", ".md", ".zip"},
}
# Các giá trị được phép khi lọc theo loại. Gửi giá trị khác thì tự báo lỗi 422.
Category = Literal["pdf", "word", "excel", "powerpoint", "image", "other"]


def category_of(ext: str) -> str:
    """Từ đuôi tệp suy ra nhóm, ví dụ '.docx' ra 'word'. Không thuộc nhóm nào thì trả về 'other'."""
    ext = ext.lower()
    for name, exts in CATEGORIES.items():
        if ext in exts:
            return name
    return "other"


def normalize_name(text: str) -> str:
    """Bỏ dấu, viết thường, coi các dấu - _ . là khoảng trắng. Ví dụ 'Báo cáo_ĐỒ-ÁN.docx' thành 'bao
    cao do an docx'.
    """
    # Chữ đ phải đổi riêng, vì máy tính coi nó là một chữ cái độc lập chứ không phải chữ d thêm dấu.
    text = text.replace("đ", "d").replace("Đ", "D")
    # Tách mỗi chữ có dấu thành chữ gốc và dấu, ví dụ á thành a và dấu sắc.
    text = unicodedata.normalize("NFD", text)
    # Bỏ hết các dấu vừa tách ra. Mn là tên gọi của nhóm ký tự dấu.
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    # Gom khoảng trắng và các dấu nối thành một khoảng trắng.
    return re.sub(r"[\s._-]+", " ", text.lower()).strip()


def contains_pattern(query: str) -> str:
    """Đổi từ khóa thành mẫu tìm kiếm có dạng '%tu khoa%', nghĩa là chứa từ khóa ở bất kỳ vị trí nào."""
    q = normalize_name(query)
    # Trong câu lệnh tìm kiếm, dấu % và _ có nghĩa đặc biệt. Đánh dấu lại để chúng được hiểu là ký tự
    # thường, nếu không gõ % sẽ ra mọi tài liệu.
    q = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{q}%"
