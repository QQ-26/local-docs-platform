"""Băm mật khẩu (bcrypt) và phát hành / kiểm tra JWT."""

from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.config import settings

BCRYPT_ROUNDS = 12  # 2^12 = 4096 vòng lặp ≈ 250 ms mỗi lần băm — cố ý chậm để chống dò mật khẩu


def hash_password(plain: str) -> str:
    pw = plain.encode("utf-8")
    if len(pw) > 72:
        raise ValueError("Mật khẩu quá dài (tối đa 72 byte)")
    # gensalt() sinh salt ngẫu nhiên cho TỪNG mật khẩu → 2 người cùng mật khẩu vẫn khác hash
    return bcrypt.hashpw(pw, bcrypt.gensalt(rounds=BCRYPT_ROUNDS)).decode("utf-8")


def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except ValueError:
        return False


def create_access_token(user_id: int, username: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        "sub": str(user_id),  # ⚠️ PyJWT >= 2.10 yêu cầu "sub" là CHUỖI
        "username": username,
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_expire_minutes),
        "iss": settings.jwt_issuer,
    }
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict:
    """Kiểm tra chữ ký + hạn dùng + nơi phát hành. Sai bất kỳ điều gì → ném jwt.InvalidTokenError."""
    return jwt.decode(
        token,
        settings.jwt_secret,
        algorithms=[settings.jwt_algorithm],  # ⭐ chỉ chấp nhận đúng thuật toán (chống tấn công đổi "alg")
        issuer=settings.jwt_issuer,
        options={"require": ["exp", "iat", "sub", "iss"]},
    )
