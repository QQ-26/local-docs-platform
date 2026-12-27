"""Khuôn dữ liệu nhận vào và trả ra của API.

Thư viện Pydantic tự kiểm tra dữ liệu theo khuôn. Gửi sai khuôn thì người dùng nhận mã 422 mà
ta không phải viết lệnh kiểm tra. Tên lớp có đuôi In là dữ liệu nhận vào, đuôi Out là dữ liệu
trả ra.
"""

from pydantic import BaseModel, ConfigDict, EmailStr, Field


# Dữ liệu đăng ký: tên 3 đến 50 ký tự chỉ gồm chữ không dấu, số và dấu _ . -, email đúng dạng, mật
# khẩu từ 8 đến 72 ký tự. Con số 72 là giới hạn của thuật toán bcrypt.
class RegisterIn(BaseModel):
    username: str = Field(min_length=3, max_length=50, pattern=r"^[A-Za-z0-9_.-]+$")
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)


# Dữ liệu đăng nhập.
class LoginIn(BaseModel):
    username: str
    password: str


# Thông tin tài khoản trả về cho trình duyệt. Cố ý không có mật khẩu.
class UserOut(BaseModel):
    # Cho phép tạo thẳng từ một dòng lấy trong cơ sở dữ liệu.
    model_config = ConfigDict(from_attributes=True)

    id: int
    username: str
    email: EmailStr
    email_verified: bool


# Vé trả về sau khi đăng nhập. bearer nghĩa là ai cầm vé thì được dùng, expires_in là số giây còn hiệu
# lực.
class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int


# Chỉ gồm email, dùng khi xin gửi lại thư xác nhận hoặc quên mật khẩu.
class EmailIn(BaseModel):
    email: EmailStr


# Mã lấy từ đường dẫn trong email.
class EmailTokenIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)


# Mã trong email kèm mật khẩu mới.
class ResetPasswordIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    new_password: str = Field(min_length=8, max_length=72)


# Một câu thông báo đơn giản.
class MessageOut(BaseModel):
    detail: str
