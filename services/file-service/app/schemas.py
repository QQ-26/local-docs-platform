from datetime import datetime
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    original_name: str
    size_bytes: int
    content_type: str
    checksum_sha256: str | None = None
    status: str
    created_at: datetime
    is_shared: bool = False  # v3.2: tài liệu đang có đường dẫn chia sẻ còn hiệu lực
    category: str = "other"  # v3.3 — Ngày 10: pdf | word | excel | powerpoint | image | other
    folder_id: int | None = None  # v3.3 — Ngày 11: None = thư mục gốc


class DocumentPage(BaseModel):
    items: list[DocumentOut]
    total: int
    page: int
    size: int


class DownloadOut(BaseModel):
    download_url: str
    expires_in: int  # giây


# ───────── v3.2 — Tuần 3, Ngày 9: chia sẻ qua đường dẫn ─────────
class ShareCreate(BaseModel):
    expires_days: int = Field(7, ge=1, le=30)  # đường dẫn có hạn 1–30 ngày


class ShareCreated(BaseModel):
    token: str  # token GỐC — chỉ trả về MỘT lần; CSDL chỉ giữ bản băm
    expires_at: datetime


class ShareOpen(BaseModel):
    token: str = Field(min_length=20, max_length=100)


class SharedDocumentOut(BaseModel):
    share_id: int
    original_name: str
    size_bytes: int
    content_type: str
    owner_username: str
    expires_at: datetime
    received_at: datetime | None = None  # None khi chủ tài liệu tự mở đường dẫn của mình
    is_owner: bool = False


# ───────── v3.3 — Tuần 3, Ngày 10: tìm kiếm & lọc ─────────
class DocumentStats(BaseModel):
    total: int
    by_type: dict[str, int]  # đủ 6 nhóm, nhóm chưa có tài liệu = 0 → giao diện hiện "PDF (3)", "Word (0)"…


# ───────── v3.3 — Tuần 3, Ngày 11: thư mục ─────────
# Tên thư mục: bỏ khoảng trắng 2 đầu, 1–100 ký tự, không chứa / hoặc \ (tránh nhầm với dấu phân cách đường dẫn)
FolderName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100, pattern=r"^[^/\\]+$")
]


class FolderCreate(BaseModel):
    name: FolderName
    parent_id: int | None = None  # None = tạo ở thư mục gốc


class FolderRename(BaseModel):
    name: FolderName


class FolderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    parent_id: int | None
    created_at: datetime


class DocumentMove(BaseModel):
    folder_id: int | None  # BẮT BUỘC gửi; null = chuyển về thư mục gốc
