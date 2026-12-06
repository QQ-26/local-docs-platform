import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

# Import CẢ MODULE mailer/tokens (không "from app.mailer import ...") để test thay được hàm gửi mail bằng bản giả
from app import mailer, tokens
from app.config import settings
from app.database import get_db
from app.models import User
from app.schemas import (
    EmailIn,
    EmailTokenIn,
    LoginIn,
    MessageOut,
    RegisterIn,
    ResetPasswordIn,
    TokenOut,
    UserOut,
)
from app.security import create_access_token, decode_token, hash_password, verify_password

router = APIRouter(tags=["auth"])
# auto_error=False: tự trả 401. Nếu để True, thiếu token FastAPI trả 403 — sai ngữ nghĩa
bearer = HTTPBearer(auto_error=False)

# ⭐ Cùng MỘT câu trả lời dù email có tồn tại hay không → người lạ không dò được email nào đã đăng ký
SENT_IF_EXISTS = "Nếu email này thuộc một tài khoản phù hợp, chúng tôi đã gửi hướng dẫn. Vui lòng kiểm tra hộp thư."
BAD_LINK = "Link không hợp lệ, đã được sử dụng hoặc đã hết hạn"


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail=detail, headers={"WWW-Authenticate": "Bearer"})


def _find_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.email) == email.lower()))


# ─────────────────────────  đăng ký ─────────────────────────
@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    existed = db.scalar(
        select(User.id).where(or_(User.username == body.username, func.lower(User.email) == body.email.lower()))
    )
    if existed is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Username hoặc email đã tồn tại")
    try:
        password_hash = hash_password(body.password)
    except ValueError as exc:  # mật khẩu tiếng Việt có dấu có thể vượt 72 byte
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc

    user = User(username=body.username, email=body.email, password_hash=password_hash)
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:  # 2 request đăng ký trùng gửi cùng lúc
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Username hoặc email đã tồn tại") from exc
    db.refresh(user)

    # Tuần 3 – Ngày 8: gửi link xác nhận. Gửi lỗi (Mailpit tắt) → tài khoản VẪN được tạo,
    # người dùng bấm "Gửi lại email xác nhận" sau → auth-service không chết theo dịch vụ gửi mail
    raw = tokens.issue(db, user, tokens.VERIFY_EMAIL, settings.verify_token_minutes)
    mailer.send_verification(user.username, user.email, raw)
    return user


# ───────────────────────  đăng nhập + /me ───────────────────────
@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == body.username))
    # Cùng một thông báo cho "sai username" và "sai mật khẩu" → không tiết lộ username nào tồn tại
    if user is None or not user.is_active or not verify_password(body.password, user.password_hash):
        raise _unauthorized("Sai tên đăng nhập hoặc mật khẩu")
    # Kiểm tra SAU mật khẩu: chỉ người biết đúng mật khẩu mới biết tài khoản chưa xác nhận
    if not user.email_verified:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Email chưa được xác nhận. Hãy mở email xác nhận trong hộp thư")
    token = create_access_token(user.id, user.username)
    return TokenOut(access_token=token, expires_in=settings.jwt_expire_minutes * 60)


def get_current_user(
    cred: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if cred is None:
        raise _unauthorized("Thiếu token xác thực")
    try:
        payload = decode_token(cred.credentials)
        user_id = int(payload["sub"])
    except jwt.ExpiredSignatureError as exc:
        raise _unauthorized("Token đã hết hạn") from exc
    except (jwt.InvalidTokenError, ValueError) as exc:
        raise _unauthorized("Token không hợp lệ") from exc
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise _unauthorized("Tài khoản không tồn tại hoặc đã bị khóa")
    return user


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


# ─────────────────── Tuần 3 – Ngày 8: xác nhận email ───────────────────
@router.post("/verify-email", response_model=MessageOut)
def verify_email(body: EmailTokenIn, db: Session = Depends(get_db)):
    user = tokens.consume(db, body.token, tokens.VERIFY_EMAIL)
    if user is None:
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, BAD_LINK)
    user.email_verified = True
    db.commit()
    return MessageOut(detail="Xác nhận email thành công. Bây giờ bạn có thể đăng nhập.")


@router.post("/resend-verification", response_model=MessageOut, status_code=status.HTTP_202_ACCEPTED)
def resend_verification(body: EmailIn, db: Session = Depends(get_db)):
    user = _find_by_email(db, body.email)
    if user is not None and user.is_active and not user.email_verified:
        raw = tokens.issue(db, user, tokens.VERIFY_EMAIL, settings.verify_token_minutes)  # link cũ hết hiệu lực
        mailer.send_verification(user.username, user.email, raw)
    return MessageOut(detail=SENT_IF_EXISTS)


# ─────────────────── Tuần 3 – Ngày 8: quên mật khẩu ───────────────────
@router.post("/forgot-password", response_model=MessageOut, status_code=status.HTTP_202_ACCEPTED)
def forgot_password(body: EmailIn, db: Session = Depends(get_db)):
    user = _find_by_email(db, body.email)
    # ⭐ CHỈ gửi tới email ĐÃ XÁC NHẬN → link đặt lại không bao giờ rơi vào hộp thư người lạ (gõ nhầm email)
    if user is not None and user.is_active and user.email_verified:
        raw = tokens.issue(db, user, tokens.RESET_PASSWORD, settings.reset_token_minutes)
        mailer.send_password_reset(user.username, user.email, raw)
    # Mật khẩu hiện tại KHÔNG bị đổi — người lạ bấm nút này chỉ làm chủ tài khoản nhận thêm 1 email
    return MessageOut(detail=SENT_IF_EXISTS)


@router.post("/reset-password", response_model=MessageOut)
def reset_password(body: ResetPasswordIn, db: Session = Depends(get_db)):
    try:
        new_hash = hash_password(body.new_password)
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc
    user = tokens.consume(db, body.token, tokens.RESET_PASSWORD)
    if user is None or not user.is_active:
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, BAD_LINK)
    user.password_hash = new_hash
    tokens.invalidate(db, user.id, tokens.RESET_PASSWORD)  # các link đặt lại khác (nếu có) hết hiệu lực
    db.commit()
    mailer.send_password_changed(user.username, user.email)  # báo cho chủ tài khoản biết
    return MessageOut(detail="Đổi mật khẩu thành công. Hãy đăng nhập bằng mật khẩu mới.")
