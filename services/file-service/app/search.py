"""Tìm kiếm & lọc tài liệu (v3.3 — Tuần 3, Ngày 10)."""

import re
import unicodedata
from typing import Literal

# Nhóm loại tài liệu → các đuôi file thuộc nhóm. Phải khớp ALLOWED_EXTENSIONS trong routers/files.py
CATEGORIES: dict[str, set[str]] = {
    "pdf": {".pdf"},
    "word": {".doc", ".docx"},
    "excel": {".xls", ".xlsx", ".csv"},
    "powerpoint": {".ppt", ".pptx"},
    "image": {".png", ".jpg", ".jpeg"},
    "other": {".txt", ".md", ".zip"},
}
# Giá trị hợp lệ của tham số ?type= — giá trị khác FastAPI tự trả 422. Giữ khớp với các khóa của CATEGORIES
Category = Literal["pdf", "word", "excel", "powerpoint", "image", "other"]


def category_of(ext: str) -> str:
    """'.docx' → 'word'. Đuôi không thuộc nhóm nào → 'other'."""
    ext = ext.lower()
    for name, exts in CATEGORIES.items():
        if ext in exts:
            return name
    return "other"


def normalize_name(text: str) -> str:
    """'Báo cáo_ĐỒ-ÁN.docx' → 'bao cao do an docx'.

    Bỏ dấu tiếng Việt, viết thường, coi - _ . là khoảng trắng → gõ "bao cao" vẫn ra "Báo-cáo.pdf".
    Chữ đ/Đ phải đổi riêng: đó là một chữ cái độc lập chứ không phải "d + dấu", NFD không tách được.
    """
    text = text.replace("đ", "d").replace("Đ", "D")
    text = unicodedata.normalize("NFD", text)  # "á" → "a" + dấu sắc (dấu là ký tự loại Mn)
    text = "".join(ch for ch in text if unicodedata.category(ch) != "Mn")
    return re.sub(r"[\s._-]+", " ", text.lower()).strip()


def contains_pattern(query: str) -> str:
    """Từ khóa → mẫu LIKE '%...%' AN TOÀN.

    % và _ là ký tự đại diện của LIKE: không thoát thì người dùng gõ "%" sẽ khớp MỌI tài liệu.
    """
    q = normalize_name(query)
    q = q.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{q}%"
