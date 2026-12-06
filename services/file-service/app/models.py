from datetime import datetime

from sqlalchemy import CHAR, BigInteger, DateTime, ForeignKey, Index, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


class Document(Base):
    __tablename__ = "documents"
    __table_args__ = (
        # Phục vụ truy vấn "file của tôi, mới nhất trước".
        # Không cần khai báo DESC: PostgreSQL đọc ngược một B-tree index được.
        Index("ix_documents_owner_created", "owner_id", "created_at"),
        {"schema": "files"},
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # ⭐ KHÔNG có ForeignKey sang auth.users — service này không được ràng buộc cứng vào dữ liệu service khác
    owner_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    original_name: Mapped[str] = mapped_column(String(255), nullable=False)
    object_key: Mapped[str] = mapped_column(String(512), unique=True, nullable=False)
    size_bytes: Mapped[int] = mapped_column(BigInteger, nullable=False)
    content_type: Mapped[str] = mapped_column(String(127), nullable=False)
    checksum_sha256: Mapped[str | None] = mapped_column(CHAR(64))
    # uploading → ready → deleting : xử lý "giao dịch" giữa Postgres và MinIO
    status: Mapped[str] = mapped_column(String(16), nullable=False, server_default="uploading")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
    # v3.3 — Ngày 10: tên đã bỏ dấu + viết thường ("bao cao do an pdf") để tìm kiếm; nhóm loại để lọc
    name_search: Mapped[str] = mapped_column(String(255), nullable=False, server_default="")
    category: Mapped[str] = mapped_column(String(16), nullable=False, server_default="other")
    # v3.3 — Ngày 11: thư mục chứa tài liệu; NULL = thư mục gốc
    folder_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("files.folders.id", ondelete="RESTRICT"), index=True
    )


class Folder(Base):
    """Thư mục sắp xếp tài liệu (v3.3 — Tuần 3, Ngày 11). Chỉ là dữ liệu trong Postgres — MinIO không biết gì."""

    __tablename__ = "folders"
    __table_args__ = (
        # Không cho 2 thư mục trùng tên trong cùng một thư mục cha.
        # ⭐ NULLS NOT DISTINCT (PostgreSQL 15+): coi mọi parent_id = NULL (thư mục gốc) là BẰNG nhau.
        #    Mặc định NULL ≠ NULL nên UNIQUE thường KHÔNG chặn được 2 thư mục gốc trùng tên.
        UniqueConstraint(
            "owner_id", "parent_id", "name", name="uq_folders_owner_parent_name", postgresql_nulls_not_distinct=True
        ),
        {"schema": "files"},
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    owner_id: Mapped[int] = mapped_column(BigInteger, nullable=False)  # giống documents: KHÔNG khóa ngoại sang auth
    # Thư mục cha — khóa ngoại trỏ về CHÍNH bảng này; NULL = nằm ở thư mục gốc.
    # RESTRICT: CSDL từ chối xóa thư mục còn thư mục con (lớp bảo vệ thứ hai, sau kiểm tra trong code)
    parent_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("files.folders.id", ondelete="RESTRICT"), index=True
    )
    name: Mapped[str] = mapped_column(String(100), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Share(Base):
    """Đường dẫn chia sẻ một tài liệu (v3.2 — Tuần 3, Ngày 9)."""

    __tablename__ = "shares"
    __table_args__ = {"schema": "files"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # Khóa ngoại được phép: cùng schema, cùng service. Xóa tài liệu → xóa luôn mọi đường dẫn của nó
    document_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("files.documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Tên người chia sẻ, chép từ claim "username" của JWT lúc tạo đường dẫn
    # → file-service KHÔNG phải gọi sang auth-service để hỏi tên
    owner_username: Mapped[str] = mapped_column(String(50), nullable=False)
    # ⭐ Chỉ lưu SHA-256 của token (giống auth.tokens) — lộ CSDL cũng không dùng được đường dẫn
    token_hash: Mapped[str] = mapped_column(CHAR(64), unique=True, nullable=False)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    revoked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # khác NULL = đã ngừng chia sẻ
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class ShareRecipient(Base):
    """Người đã mở đường dẫn khi đang đăng nhập → tài liệu hiện trong mục "Được chia sẻ với tôi"."""

    __tablename__ = "share_recipients"
    __table_args__ = {"schema": "files"}

    share_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("files.shares.id", ondelete="CASCADE"), primary_key=True
    )
    # ⭐ Giống owner_id: KHÔNG có khóa ngoại sang auth.users
    recipient_id: Mapped[int] = mapped_column(BigInteger, primary_key=True, index=True)
    received_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
