"""Soát vé đăng nhập cho mọi địa chỉ API của file-service.

Dịch vụ này tự soát vé bằng chìa khóa bí mật chung, không hỏi auth-service. Vì vậy auth-service
có tắt thì người đã đăng nhập vẫn dùng được tài liệu của mình.
"""

from dataclasses import dataclass

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import settings

# Đọc vé từ phần đầu của yêu cầu, nơi ghi Authorization: Bearer và chuỗi vé.
bearer = HTTPBearer(auto_error=False)


# Thông tin người đang gọi, gồm mã số và tên đăng nhập. frozen nghĩa là tạo xong thì không sửa được.
@dataclass(frozen=True)
class CurrentUser:
    id: int
    username: str


# Tạo lỗi 401, nghĩa là chưa chứng minh được mình là ai.
def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail=detail, headers={"WWW-Authenticate": "Bearer"})


# Hàm soát vé. FastAPI tự chạy hàm này trước khi vào hàm xử lý chính.
def get_current_user(cred: HTTPAuthorizationCredentials | None = Depends(bearer)) -> CurrentUser:
    if cred is None:
        raise _unauthorized("Thiếu token xác thực")
    try:
        # Kiểm tra con dấu, hạn dùng, nơi phát và các mục bắt buộc. Sai một điều là nhảy xuống phần
        # except.
        payload = jwt.decode(
            cred.credentials,
            settings.jwt_secret,
            algorithms=[settings.jwt_algorithm],
            issuer=settings.jwt_issuer,
            options={"require": ["exp", "sub", "iss"]},
        )
        user_id = int(payload["sub"])
        # Lấy mã số và tên người dùng ghi trên vé.
        return CurrentUser(id=user_id, username=str(payload.get("username") or f"user{user_id}"))
    except jwt.ExpiredSignatureError as exc:
        raise _unauthorized("Token đã hết hạn") from exc
    except (jwt.InvalidTokenError, ValueError) as exc:
        raise _unauthorized("Token không hợp lệ") from exc


def get_current_user_id(user: CurrentUser = Depends(get_current_user)) -> int:
    """Phần lớn API chỉ cần mã số người dùng nên có thêm hàm rút gọn này."""
    return user.id
