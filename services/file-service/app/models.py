# Mô tả các bảng của file-service bằng lớp Python. Mỗi lớp là một bảng, mỗi dòng bên trong là một cột.
#
# Vài từ hay gặp:
# - primary_key là khóa chính, con số riêng của mỗi dòng.
# - ForeignKey là khóa ngoại, ô này trỏ sang một dòng ở bảng khác.
# - ondelete CASCADE là xóa dòng cha thì dòng con bị xóa theo.
# - ondelete RESTRICT là không cho xóa dòng cha khi còn dòng con.
# - index là mục lục giúp tìm nhanh, giống mục lục cuối sách.

from datetime import datetime

from sqlalchemy import CHAR, BigInteger, CheckConstraint, DateTime, ForeignKey, Index, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


# Bảng tài liệu. Chỉ lưu thông tin về tệp, còn nội dung tệp nằm trong kho MinIO.
class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        # Mục lục phục vụ câu hỏi hay gặp nhất: các tệp của tôi, mới nhất xếp trước.
        Index("ix_documents_owner_created", "owner_id", "created_at"),
        {"schema": "files"},
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # Mã số chủ tài liệu. Cố ý không nối khóa ngoại sang bảng users, vì bảng đó thuộc auth-service và
    # hai dịch vụ phải độc lập.
    owner_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # Tên tệp do người dùng đặt.
    original_name: Mapped[str] = mapped_column(String(255), nullable=False)
    # Tên thật của tệp trong kho MinIO, là chuỗi ngẫu nhiên nên không trùng nhau.
    object_key: Mapped[str] = mapped_column(String(512), unique=True, nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # Loại tệp, ví dụ application/pdf.
    content_type: Mapped[str] = mapped_column(String(127), nullable=False)
    # Dấu vân tay của nội dung tệp. Nội dung khác một chữ là dấu vân tay khác.
    checksum_sha256: Mapped[str | None] = mapped_column(CHAR(64))
    # Trạng thái: uploading là đang tải lên, ready là dùng được, trashed là nằm trong thùng rác, deleting
    # là đang xóa vĩnh viễn.
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="uploading")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    # Tên đã bỏ dấu và viết thường để tìm kiếm, và nhóm loại tệp để lọc.
    name_search: Mapped[str] = mapped_column(String(255), nullable=False, server_default="")
    category: Mapped[str] = mapped_column(String(16), nullable=False, server_default="other")
    # Tài liệu nằm trong thư mục nào. Để trống là thư mục gốc.
    folder_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("files.folders.id", ondelete="RESTRICT"), index=True
    )
    # Lúc chuyển vào thùng rác. Để trống là chưa bị xóa.
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class Folder(Base):
    """Bảng thư mục. Thư mục chỉ là dữ liệu trong bảng này, kho MinIO không biết gì về thư mục."""

    __tablename__ = "folders"
    # Không cho hai thư mục trùng tên trong cùng một thư mục cha. Bình thường cơ sở dữ liệu coi các ô
    # trống là khác nhau, nên phải bật nulls_not_distinct thì mới chặn được trùng tên ở thư mục gốc.
    __table_args__ = (
        UniqueConstraint(
            "owner_id", "parent_id", "name", name="uq_folders_owner_parent_name", postgresql_nulls_not_distinct=True
        ),
        {"schema": "files"},
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    # Thư mục cha, trỏ về chính bảng này. Để trống là nằm ở gốc.
    parent_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("files.folders.id", ondelete="RESTRICT"), index=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Share(Base):
    """Bảng đường dẫn chia sẻ. Mỗi đường dẫn trỏ tới đúng một tài liệu hoặc đúng một thư mục."""

    __tablename__ = "shares"
    __table_args__ = (
        CheckConstraint("num_nonnulls(document_id, folder_id) = 1", name="ck_shares_one_target"),
        {"schema": "files"},
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # Đường dẫn này chia sẻ tài liệu nào hoặc thư mục nào. Xóa thứ được chia sẻ thì đường dẫn mất theo.
    document_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("files.documents.id", ondelete="CASCADE"), index=True
    )
    folder_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("files.folders.id", ondelete="CASCADE"), index=True
    )
    # Tên người chia sẻ, chép từ vé đăng nhập lúc tạo đường dẫn, nhờ đó không phải hỏi auth-service.
    owner_username: Mapped[str] = mapped_column(String(50), nullable=False)
    # Chỉ lưu bản băm của mã chia sẻ, không lưu mã gốc.
    token_hash: Mapped[str] = mapped_column(CHAR(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # Thời điểm ngừng chia sẻ. Còn trống nghĩa là vẫn đang chia sẻ.
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class ShareRecipient(Base):
    """Bảng người nhận: ai đã mở đường dẫn nào. Nhờ bảng này mà có mục Được chia sẻ với tôi."""

    __tablename__ = "share_recipients"
    __table_args__ = {"schema": "files"}

    # Hai cột đầu cùng làm khóa chính nên mỗi người chỉ có một dòng cho mỗi đường dẫn.
    share_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("files.shares.id", ondelete="CASCADE"), primary_key=True
    )
    # Mã số người nhận, cũng không nối khóa ngoại sang auth-service.
    recipient_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, index=True)
    # Tên người nhận, chép từ vé đăng nhập lúc mở đường dẫn, để chủ biết ai đang xem.
    recipient_username: Mapped[str] = mapped_column(String(50), nullable=False)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    # Thời điểm chủ ngừng chia sẻ với riêng người này. Còn trống nghĩa là vẫn xem được.
    blocked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
