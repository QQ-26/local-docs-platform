"""Token dùng một lần cho link trong email (Tuần 3 – Ngày 8).

- Token gốc: 32 byte ngẫu nhiên (256 bit) từ `secrets` — không thể đoán hay dò thử.
- CSDL chỉ lưu SHA-256 của token. Token là chuỗi ngẫu nhiên 256 bit nên băm 1 lần là đủ
  (không cần bcrypt như mật khẩu — không ai dò được không gian 2^256).
- Mỗi token: đúng 1 mục đích, có hạn dùng, dùng xong là hết; tạo token mới thì token cũ cùng mục đích bị vô hiệu.
"""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import Token, User

VERIFY_EMAIL = "verify_email"
RESET_PASSWORD = "reset_password"


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _now() -> datetime:
    return datetime.now(timezone.utc)


def invalidate(db: Session, user_id: int, purpose: str) -> None:
    """Vô hiệu hóa mọi token CHƯA dùng của user cho mục đích này (không commit)."""
    db.execute(
        update(Token)
        .where(Token.user_id == user_id, Token.purpose == purpose, Token.used_at.is_(None))
        .values(used_at=_now())
    )


def issue(db: Session, user: User, purpose: str, minutes: int) -> str:
    """Tạo token mới và trả về token GỐC (chỉ để gửi qua email — không lưu ở đâu cả)."""
    invalidate(db, user.id, purpose)  # link cũ hết hiệu lực khi xin link mới
    raw = secrets.token_urlsafe(32)
    expires_at = _now() + timedelta(minutes=minutes)
    db.add(Token(user_id=user.id, purpose=purpose, token_hash=_hash(raw), expires_at=expires_at))
    db.commit()
    return raw


def consume(db: Session, raw: str, purpose: str) -> User | None:
    """Token hợp lệ → đánh dấu đã dùng, trả về user. Sai / hết hạn / đã dùng → None.

    KHÔNG commit: người gọi commit cùng lúc với thay đổi của mình (vd. đổi mật khẩu) → cùng một transaction.
    """
    token = db.scalar(
        select(Token)
        .where(Token.token_hash == _hash(raw), Token.purpose == purpose)
        .with_for_update()  # khóa dòng: 2 request dùng cùng 1 link gửi đồng thời → chỉ 1 request thành công
    )
    if token is None or token.used_at is not None or token.expires_at <= _now():
        return None
    token.used_at = _now()
    return db.get(User, token.user_id)
