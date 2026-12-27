"""Mã dùng một lần đặt trong đường dẫn gửi qua email.

Mã gốc là chuỗi ngẫu nhiên 256 bit, không thể đoán. Cơ sở dữ liệu chỉ giữ bản băm của mã.

Mỗi mã chỉ dùng cho một mục đích, có hạn, và dùng xong là hết tác dụng. Xin mã mới thì mã cũ bị
hủy.

Vì mã đã ngẫu nhiên và rất dài nên băm nhanh bằng SHA-256 là đủ, không cần bcrypt chậm như với
mật khẩu do người tự đặt.
"""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import Token, User

# Hai mục đích của mã.
VERIFY_EMAIL = "verify_email"
RESET_PASSWORD = "reset_password"


# Băm mã bằng SHA-256, ra 64 ký tự. Dấu gạch dưới đầu tên nghĩa là hàm chỉ dùng trong tệp này.
def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


# Giờ hiện tại theo giờ quốc tế UTC, để không lệch múi giờ.
def _now() -> datetime:
    return datetime.now(timezone.utc)


def invalidate(db: Session, user_id: int, purpose: str) -> None:
    """Hủy mọi mã chưa dùng của một người cho cùng mục đích. Chưa chốt vào cơ sở dữ liệu, nơi gọi hàm
    sẽ chốt.
    """
    db.execute(
        update(Token)
        .where(Token.user_id == user_id, Token.purpose == purpose, Token.used_at.is_(None))
        .values(used_at=_now())
    )


def issue(db: Session, user: User, purpose: str, minutes: int) -> str:
    """Tạo mã mới. Trả về mã gốc để đặt vào email, còn cơ sở dữ liệu chỉ lưu bản băm."""
    # Đường dẫn cũ hết tác dụng khi xin đường dẫn mới.
    invalidate(db, user.id, purpose)
    raw = secrets.token_urlsafe(32)
    expires_at = _now() + timedelta(minutes=minutes)
    db.add(Token(user_id=user.id, purpose=purpose, token_hash=_hash(raw), expires_at=expires_at))
    db.commit()
    return raw


def consume(db: Session, raw: str, purpose: str) -> User | None:
    """Dùng một mã. Mã đúng thì đánh dấu đã dùng và trả về chủ tài khoản. Mã sai, hết hạn hoặc đã dùng
    thì trả về None. Hàm không tự chốt, để nơi gọi chốt cùng lúc với việc của mình, ví dụ đổi mật
    khẩu.
    """
    token = db.scalar(
        select(Token)
        .where(Token.token_hash == _hash(raw), Token.purpose == purpose)
        # Khóa dòng này lại trong lúc xử lý. Hai người bấm cùng một đường dẫn cùng lúc thì chỉ một
        # người thành công.
        .with_for_update()
    )
    # Ba lý do bị từ chối: không tìm thấy, đã dùng rồi, hoặc đã quá hạn.
    if token is None or token.used_at is not None or token.expires_at <= _now():
        return None
    token.used_at = _now()
    return db.get(User, token.user_id)
