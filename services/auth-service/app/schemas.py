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


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_in: int  # giây