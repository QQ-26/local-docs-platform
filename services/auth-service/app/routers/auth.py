import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.config import settings
from app.database import get_db
from app.models import User
from app.schemas import LoginIn, RegisterIn, TokenOut, UserOut
from app.security import create_access_token, decode_token, hash_password, verify_password

router = APIRouter(tags=["auth"])
# auto_error=False: tự trả 401. Nếu để True, thiếu token FastAPI trả 403 — sai ngữ nghĩa
bearer = HTTPBearer(auto_error=False)


def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail=detail, headers={"WWW-Authenticate": "Bearer"})


# ─────────────────────────  đăng ký ─────────────────────────
@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    existed = db.scalar(select(User.id).where(or_(User.username == body.username, User.email == body.email)))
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
    return user


# ───────────────────────  đăng nhập + /me ───────────────────────
@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == body.username))
    # Cùng một thông báo cho "sai username" và "sai mật khẩu" → không tiết lộ username nào tồn tại
    if user is None or not user.is_active or not verify_password(body.password, user.password_hash):
        raise _unauthorized("Sai tên đăng nhập hoặc mật khẩu")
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