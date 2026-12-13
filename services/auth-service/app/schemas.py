"""Định nghĩa dữ liệu vào/ra. Pydantic tự kiểm tra — sai thì FastAPI trả 422."""

from pydantic import BaseModel, ConfigDict, EmailStr, Field


class RegisterIn(BaseModel):
    username: str = Field(min_length=3, max_length=50, pattern=r"^[A-Za-z0-9_.-]+$")
    email: EmailStr
    password: str = Field(min_length=8, max_length=72)  # bcrypt chỉ dùng 72 byte đầu


class LoginIn(BaseModel):
    username: str
    password: str


class UserOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)  # cho phép tạo từ object SQLAlchemy

    id: int
    username: str
    email: EmailStr
    email_verified: bool


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int  # giây


# ───────── Tuần 3 – Ngày 8: xác nhận email + quên mật khẩu ─────────
class EmailIn(BaseModel):
    email: EmailStr


class EmailTokenIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)  # token_urlsafe(32) dài 43 ký tự


class ResetPasswordIn(BaseModel):
    token: str = Field(min_length=20, max_length=200)
    new_password: str = Field(min_length=8, max_length=72)


class MessageOut(BaseModel):
    detail: str
