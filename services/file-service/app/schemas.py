# Khuôn dữ liệu nhận vào và trả ra của file-service. Pydantic tự kiểm tra theo khuôn, gửi sai thì
# người dùng nhận mã 422.

from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints


# Thông tin một tài liệu trả về cho trình duyệt.
class DocumentOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    original_name: str
    size_bytes: int
    content_type: str
    checksum_sha256: str | None = None
    status: str
    created_at: datetime
    # Tài liệu có đang được chia sẻ không, thuộc nhóm nào, nằm trong thư mục nào.
    is_shared: bool = False
    category: str = "other"
    folder_id: int | None = None


# Tài liệu trong thùng rác, có thêm lúc bị xóa.
class TrashedDocumentOut(DocumentOut):
    deleted_at: datetime


# Một trang danh sách: các tài liệu, tổng số, trang thứ mấy, mỗi trang bao nhiêu.
class DocumentPage(BaseModel):
    items: list[DocumentOut]
    total: int
    page: int
    size: int


# Một dòng trong danh sách của trang chính. Tài liệu của mình có id, tài liệu được chia sẻ có share_id.
# Tài liệu nằm trong thư mục được chia sẻ có cả hai.
class BrowseItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    # own là của mình, shared là người khác chia sẻ cho mình.
    kind: Literal["own", "shared"]
    id: int | None
    share_id: int | None
    original_name: str
    size_bytes: int
    content_type: str
    category: str
    folder_id: int | None
    is_shared: bool = False
    # Tên người chia sẻ và hạn dùng, chỉ có ở tài liệu được chia sẻ.
    owner_username: str | None
    expires_at: datetime | None
    # Mốc thời gian để sắp xếp: ngày tải lên, ngày nhận hoặc ngày xóa.
    time: datetime


# Một thư mục trong danh sách của trang chính. Thư mục được chia sẻ có share_id và tên người chia sẻ.
class BrowseFolder(BaseModel):
    kind: Literal["own", "shared"]
    id: int
    share_id: int | None = None
    name: str
    owner_username: str | None = None
    expires_at: datetime | None = None


# Tên và mã của một thư mục trên thanh đường dẫn.
class FolderStep(BaseModel):
    id: int
    name: str


# Một trang danh sách. total là số tài liệu của danh sách để chia trang, còn by_type đếm theo từng loại và
# tính cả tài liệu trong thư mục con.
class BrowsePage(BaseModel):
    # Thư mục đề xuất ở Trang chủ, hoặc các thư mục được chia sẻ.
    folders: list[BrowseFolder] = []
    # Đường đi từ thư mục được chia sẻ tới thư mục đang mở.
    path: list[FolderStep] = []
    items: list[BrowseItem]
    total: int
    page: int
    size: int
    by_type: dict[str, int]


# Đường dẫn tải tệp và số giây còn hiệu lực.
class DownloadOut(BaseModel):
    download_url: str
    expires_in: int


# Yêu cầu tạo đường dẫn chia sẻ, có hạn từ 1 đến 30 ngày, mặc định 7.
class ShareCreate(BaseModel):
    expires_days: int = Field(7, ge=1, le=30)


# Mã chia sẻ gốc chỉ trả về đúng một lần này, vì cơ sở dữ liệu chỉ giữ bản băm.
class ShareCreated(BaseModel):
    token: str
    expires_at: datetime


# Một người nhận trong danh sách mà chủ xem được. blocked là đã bị ngừng chia sẻ.
class RecipientOut(BaseModel):
    user_id: int
    username: str
    received_at: datetime
    blocked: bool


# Mã mà người nhận gửi lên khi mở đường dẫn.
class ShareOpen(BaseModel):
    token: str = Field(min_length=20, max_length=100)


# Thông tin tài liệu được chia sẻ, hiện cho người nhận.
class SharedDocumentOut(BaseModel):
    share_id: int
    original_name: str
    size_bytes: int
    content_type: str
    owner_username: str
    expires_at: datetime
    # Đường dẫn trỏ tới tài liệu hay thư mục. Thư mục thì original_name là tên thư mục, kích thước bằng 0.
    kind: Literal["document", "folder"] = "document"
    # Để trống khi chính chủ tài liệu mở đường dẫn của mình.
    received_at: datetime | None = None
    is_owner: bool = False


# Số tài liệu theo từng nhóm, để hiện các nút như PDF (3).
class DocumentStats(BaseModel):
    total: int
    by_type: dict[str, int]


# Dung lượng đã dùng và tổng dung lượng được dùng của một người, tính bằng byte.
class StorageOut(BaseModel):
    used_bytes: int
    quota_bytes: int


# Quy tắc đặt tên thư mục: bỏ khoảng trắng hai đầu, dài 1 đến 100 ký tự, không chứa dấu gạch chéo.
FolderName = Annotated[
    str, StringConstraints(strip_whitespace=True, min_length=1, max_length=100, pattern=r"^[^/\\]+$")
]


# Tạo thư mục. parent_id để trống là tạo ở thư mục gốc.
class FolderCreate(BaseModel):
    name: FolderName
    parent_id: int | None = None


# Đổi tên thư mục.
class FolderRename(BaseModel):
    name: FolderName


# Thông tin thư mục trả về.
class FolderOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    parent_id: int | None
    created_at: datetime
    is_shared: bool = False


# Một tài liệu khi tải cả thư mục. folder là đường đi tới thư mục chứa nó, ví dụ Đồ án/Báo cáo.
class FolderFile(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    original_name: str
    size_bytes: int
    folder: str


# Toàn bộ những gì có trong một thư mục, để giao diện gói thành tệp zip. folders có cả thư mục trống.
class FolderContents(BaseModel):
    name: str
    folders: list[str]
    files: list[FolderFile]


# Chuyển tài liệu sang thư mục khác. Bắt buộc phải gửi folder_id, gửi null là chuyển về gốc.
class DocumentMove(BaseModel):
    folder_id: int | None
