# Mô tả các bảng của auth-service bằng lớp Python. Mỗi lớp là một bảng, mỗi dòng bên trong là một cột,
# mỗi đối tượng là một dòng dữ liệu.
#
# Vài từ hay gặp:
# - primary_key là khóa chính, con số riêng của mỗi dòng, không trùng ai.
# - unique là không được trùng.
# - nullable=False là bắt buộc phải có giá trị.
# - server_default là giá trị cơ sở dữ liệu tự điền khi ta không ghi.
# - ForeignKey là khóa ngoại, ô này trỏ sang một dòng ở bảng khác.

from datetime import datetime

from sqlalchemy import CHAR, BigInteger, Boolean, DateTime, ForeignKey, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database import Base


# Bảng tài khoản.
class User(Base):
    __tablename__ = "users"
    # Bảng nằm trong ngăn auth, ngăn riêng của dịch vụ này.
    __table_args__ = {"schema": "auth"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    username: Mapped[str] = mapped_column(String(50), unique=True, nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, nullable=False)
    # Chỉ lưu bản băm của mật khẩu, không lưu mật khẩu gốc.
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    # Tài khoản còn hoạt động hay đã bị khóa.
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="true")
    # Chưa bấm đường dẫn xác nhận trong email thì ô này là false và chưa đăng nhập được.
    email_verified: Mapped[bool] = mapped_column(Boolean, nullable=False, server_default="false")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())


class Token(Base):
    """Bảng mã dùng một lần gửi qua email, dùng cho xác nhận email và đặt lại mật khẩu."""

    __tablename__ = "tokens"
    __table_args__ = {"schema": "auth"}

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    # Mã này của ai. Hai bảng cùng thuộc một dịch vụ nên được phép nối khóa ngoại. Xóa tài khoản thì
    # mã bị xóa theo.
    user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("auth.users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # Dùng để làm gì, verify_email hoặc reset_password.
    purpose: Mapped[str] = mapped_column(String(16), nullable=False)
    # Chỉ lưu bản băm SHA-256 của mã. Kẻ xấu đọc được bảng này cũng không ghép lại được đường dẫn
    # trong email.
    token_hash: Mapped[str] = mapped_column(CHAR(64), unique=True, nullable=False)
    # Thời điểm hết hạn.
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    # Thời điểm đã dùng. Còn trống nghĩa là chưa dùng.
    used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, server_default=func.now())
