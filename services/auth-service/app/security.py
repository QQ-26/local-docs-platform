"""Hai việc bảo mật cốt lõi: băm mật khẩu và làm vé đăng nhập JWT.

Băm là biến mật khẩu thành một chuỗi không thể đổi ngược lại, giống xay thịt: từ thịt xay không
ghép lại được miếng thịt. Khi đăng nhập, ta băm mật khẩu vừa gõ rồi so với chuỗi đã lưu.

JWT là vé có đóng dấu. Trên vé ghi người dùng là ai và hạn đến lúc nào. Ai cũng đọc được vé
nhưng không sửa được, vì sửa là con dấu không còn khớp.
"""

from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.config import settings

# Mức 12 nghĩa là lặp 2 mũ 12, tức 4096 vòng, mất khoảng 250 mili giây. Cố ý chậm để kẻ dò mật khẩu
# không thử được nhiều.
BCRYPT_ROUNDS = 12


# Băm mật khẩu trước khi lưu. encode đổi chữ thành byte vì bcrypt làm việc trên byte.
def hash_password(plain: str) -> str:
    pw = plain.encode("utf-8")
    # bcrypt chỉ dùng 72 byte đầu nên từ chối mật khẩu dài hơn. Tệp schemas.py chỉ nhận ký tự không dấu,
    # mỗi ký tự 1 byte, nên bình thường không bao giờ chạm tới dòng này.
    if len(pw) > 72:
        raise ValueError("Mật khẩu quá dài (tối đa 72 byte)")
    # gensalt tạo một chuỗi ngẫu nhiên trộn vào mật khẩu, gọi là muối. Nhờ đó hai người đặt cùng mật
    # khẩu vẫn có bản băm khác nhau.
    return bcrypt.hashpw(pw, bcrypt.gensalt(rounds=BCRYPT_ROUNDS)).decode("utf-8")


# Kiểm tra mật khẩu người dùng vừa gõ có khớp bản băm đã lưu không.
def verify_password(plain: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(plain.encode("utf-8"), hashed.encode("utf-8"))
    except ValueError:
        return False


# Làm vé sau khi đăng nhập đúng.
def create_access_token(user_id: int, username: str) -> str:
    now = datetime.now(timezone.utc)
    payload = {
        # sub là mã số người dùng, bắt buộc ở dạng chữ. iat là lúc phát vé, exp là lúc hết hạn, iss là
        # nơi phát vé.
        "sub": str(user_id),
        "username": username,
        "iat": now,
        "exp": now + timedelta(minutes=settings.jwt_expire_minutes),
        "iss": settings.jwt_issuer,
    }
    # Đóng dấu vé bằng chìa khóa bí mật JWT_SECRET.
    return jwt.encode(payload, settings.jwt_secret, algorithm=settings.jwt_algorithm)


def decode_token(token: str) -> dict:
    """Soát vé: con dấu có đúng không, còn hạn không, có đúng nơi phát không. Sai một điều là báo lỗi."""
    return jwt.decode(
        token,
        settings.jwt_secret,
        # Chỉ chấp nhận đúng một cách đóng dấu, để kẻ xấu không đổi sang cách yếu hơn.
        algorithms=[settings.jwt_algorithm],
        issuer=settings.jwt_issuer,
        # Vé thiếu một trong bốn mục này cũng bị từ chối.
        options={"require": ["exp", "iat", "sub", "iss"]},
    )
