# Các địa chỉ API về tài khoản. Trình duyệt gọi /api/auth/register thì Nginx cắt phần đầu và dịch vụ
# này nhận /register.
#
# Cách đọc một hàm API:
# - Dòng @router.post("/login") nghĩa là hàm bên dưới chạy khi có người gửi dữ liệu tới /login.
# - body là dữ liệu người dùng gửi lên, đã được kiểm tra theo khuôn trong schemas.py.
# - Depends(get_db) nghĩa là FastAPI tự mở sẵn một phiên cơ sở dữ liệu rồi đưa vào biến db.
# - raise HTTPException là dừng lại và báo lỗi kèm mã số cho trình duyệt.

import jwt
from fastapi import APIRouter, Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

# Import cả tệp mailer thay vì từng hàm, để bài kiểm thử thay được hàm gửi thư bằng hàm giả.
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
# Đọc vé từ phần đầu của yêu cầu. auto_error=False để ta tự trả mã 401 khi thiếu vé.
bearer = HTTPBearer(auto_error=False)

# Luôn trả cùng một câu dù email có trong hệ thống hay không, để người lạ không dò được ai đã đăng ký.
SENT_IF_EXISTS = "Nếu email này thuộc một tài khoản phù hợp, chúng tôi đã gửi hướng dẫn. Vui lòng kiểm tra hộp thư."
BAD_LINK = "Link không hợp lệ, đã được sử dụng hoặc đã hết hạn"


# Tạo lỗi 401, nghĩa là chưa chứng minh được mình là ai.
def _unauthorized(detail: str) -> HTTPException:
    return HTTPException(status.HTTP_401_UNAUTHORIZED, detail=detail, headers={"WWW-Authenticate": "Bearer"})


# Tìm tài khoản theo email, không phân biệt chữ hoa chữ thường.
def _find_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(func.lower(User.email) == email.lower()))


# ---- Đăng ký ----
@router.post("/register", response_model=UserOut, status_code=status.HTTP_201_CREATED)
def register(body: RegisterIn, db: Session = Depends(get_db)):
    # Xem tên đăng nhập hoặc email đã có người dùng chưa. Có rồi thì báo mã 409, nghĩa là bị trùng.
    existed = db.scalar(
        select(User.id).where(or_(User.username == body.username, func.lower(User.email) == body.email.lower()))
    )
    if existed is not None:
        raise HTTPException(status.HTTP_409_CONFLICT, "Username hoặc email đã tồn tại")
    try:
        password_hash = hash_password(body.password)
    # Khuôn RegisterIn đã chặn mật khẩu quá dài. Đây là lớp chặn thứ hai, cũng báo mã 422.
    except ValueError as exc:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_ENTITY, str(exc)) from exc

    # Tạo dòng mới trong bảng users. add là đưa vào danh sách chờ, commit là ghi thật.
    user = User(username=body.username, email=body.email, password_hash=password_hash)
    db.add(user)
    try:
        db.commit()
    # Hai người gửi cùng một tên đúng cùng lúc thì bước kiểm tra ở trên có thể cho cả hai qua. Khi đó
    # chính cơ sở dữ liệu chặn lại, ta hủy thao tác và báo trùng.
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(status.HTTP_409_CONFLICT, "Username hoặc email đã tồn tại") from exc
    db.refresh(user)

    # Tạo mã xác nhận rồi gửi thư. Gửi thư lỗi thì tài khoản vẫn được tạo, người dùng bấm gửi lại sau.
    raw = tokens.issue(db, user, tokens.VERIFY_EMAIL, settings.verify_token_minutes)
    mailer.send_verification(user.username, user.email, raw)
    return user


# ---- Đăng nhập ----
@router.post("/login", response_model=TokenOut)
def login(body: LoginIn, db: Session = Depends(get_db)):
    user = db.scalar(select(User).where(User.username == body.username))
    # Sai tên hay sai mật khẩu đều báo cùng một câu, để kẻ xấu không biết tên nào có thật.
    if user is None or not user.is_active or not verify_password(body.password, user.password_hash):
        raise _unauthorized("Sai tên đăng nhập hoặc mật khẩu")
    # Kiểm tra sau mật khẩu, nên chỉ người biết đúng mật khẩu mới biết tài khoản chưa xác nhận. Mã 403
    # nghĩa là đã biết bạn là ai nhưng chưa được phép.
    if not user.email_verified:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Email chưa được xác nhận. Hãy mở email xác nhận trong hộp thư")
    # Mọi thứ đúng thì phát vé.
    token = create_access_token(user.id, user.username)
    return TokenOut(access_token=token, expires_in=settings.jwt_expire_minutes * 60)


# ---- Soát vé, dùng cho các địa chỉ cần đăng nhập ----
def get_current_user(
    cred: HTTPAuthorizationCredentials | None = Depends(bearer),
    db: Session = Depends(get_db),
) -> User:
    if cred is None:
        raise _unauthorized("Thiếu token xác thực")
    try:
        # Mở vé, kiểm tra con dấu và lấy mã số người dùng.
        payload = decode_token(cred.credentials)
        user_id = int(payload["sub"])
    except jwt.ExpiredSignatureError as exc:
        raise _unauthorized("Token đã hết hạn") from exc
    except (jwt.InvalidTokenError, ValueError) as exc:
        raise _unauthorized("Token không hợp lệ") from exc
    # Vé đúng nhưng tài khoản đã bị xóa hoặc bị khóa thì vẫn từ chối.
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise _unauthorized("Tài khoản không tồn tại hoặc đã bị khóa")
    return user


# Trả về thông tin của chính người đang đăng nhập.
@router.get("/me", response_model=UserOut)
def me(user: User = Depends(get_current_user)):
    return user


# ---- Xác nhận email ----
@router.post("/verify-email", response_model=MessageOut)
def verify_email(body: EmailTokenIn, db: Session = Depends(get_db)):
    # Dùng mã trong đường dẫn. Mã sai, hết hạn hoặc đã dùng thì báo mã 400.
    user = tokens.consume(db, body.token, tokens.VERIFY_EMAIL)
    if user is None:
        db.rollback()
        raise HTTPException(status.HTTP_400_BAD_REQUEST, BAD_LINK)
    # Đánh dấu đã xác nhận rồi chốt vào cơ sở dữ liệu.
    user.email_verified = True
    db.commit()
    return MessageOut(detail="Xác nhận email thành công. Bây giờ bạn có thể đăng nhập.")


# Gửi lại thư xác nhận. Chỉ gửi khi tài khoản có thật và chưa xác nhận, nhưng câu trả lời lúc nào cũng
# giống nhau.
@router.post("/resend-verification", response_model=MessageOut, status_code=status.HTTP_202_ACCEPTED)
def resend_verification(body: EmailIn, db: Session = Depends(get_db)):
    user = _find_by_email(db, body.email)
    if user is not None and user.is_active and not user.email_verified:
        raw = tokens.issue(db, user, tokens.VERIFY_EMAIL, settings.verify_token_minutes)
        mailer.send_verification(user.username, user.email, raw)
    return MessageOut(detail=SENT_IF_EXISTS)


# ---- Quên mật khẩu ----
# Chỉ gửi thư tới email đã xác nhận, nên đường dẫn không rơi vào hộp thư của người lạ khi ai đó gõ
# nhầm email lúc đăng ký. Mật khẩu hiện tại chưa bị đổi ở bước này.
@router.post("/forgot-password", response_model=MessageOut, status_code=status.HTTP_202_ACCEPTED)
def forgot_password(body: EmailIn, db: Session = Depends(get_db)):
    user = _find_by_email(db, body.email)
    if user is not None and user.is_active and user.email_verified:
        raw = tokens.issue(db, user, tokens.RESET_PASSWORD, settings.reset_token_minutes)
        mailer.send_password_reset(user.username, user.email, raw)
    return MessageOut(detail=SENT_IF_EXISTS)


# ---- Đặt mật khẩu mới bằng đường dẫn trong thư ----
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
    # Lưu mật khẩu mới, hủy các đường dẫn đặt lại còn sót, rồi chốt tất cả cùng một lúc.
    user.password_hash = new_hash
    tokens.invalidate(db, user.id, tokens.RESET_PASSWORD)
    db.commit()
    # Gửi thư báo cho chủ tài khoản biết.
    mailer.send_password_changed(user.username, user.email)
    return MessageOut(detail="Đổi mật khẩu thành công. Hãy đăng nhập bằng mật khẩu mới.")
