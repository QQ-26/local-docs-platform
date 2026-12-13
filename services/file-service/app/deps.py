"""Xác thực người dùng — file-service TỰ kiểm tra JWT, KHÔNG gọi mạng sang auth-service."""

from dataclasses import dataclass

import jwt
from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer

from app.config import settings

bearer = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class CurrentUser:
    id: int
    username: str  # v3.2: lấy từ claim "username" — dùng làm tên người chia sẻ


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail=detail, headers={"WWW-Authenticate": "Bearer"})


def get_current_user(cred: HTTPAuthorizationCredentials | None = Depends(bearer)) -> CurrentUser:
    if cred is None:
        raise _unauthorized("Thiếu token xác thực")
    try:
        payload = jwt.decode(
            cred.credentials,
            settings.jwt_secret,  # cùng khóa bí mật với auth-service (lấy từ .env)
            algorithms=[settings.jwt_algorithm],
            issuer=settings.jwt_issuer,
            options={"require": ["exp", "sub", "iss"]},
        )
        user_id = int(payload["sub"])
        return CurrentUser(id=user_id, username=str(payload.get("username") or f"user{user_id}"))
    except jwt.ExpiredSignatureError as exc:
        raise _unauthorized("Token đã hết hạn") from exc
    except (jwt.InvalidTokenError, ValueError) as exc:
        raise _unauthorized("Token không hợp lệ") from exc


def get_current_user_id(user: CurrentUser = Depends(get_current_user)) -> int:
    """Phần lớn API chỉ cần id người dùng."""
    return user.id
