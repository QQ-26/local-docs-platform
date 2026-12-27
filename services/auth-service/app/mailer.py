"""Gửi email cho người dùng.

Khi chạy trên máy cá nhân, thư đi tới Mailpit và xem tại http://localhost:8025. Khi triển khai
thật chỉ cần đổi SMTP_HOST và SMTP_PORT, không phải sửa mã.
"""

import logging
import smtplib
from email.message import EmailMessage

from app.config import settings

logger = logging.getLogger("app")


# Soạn một bức thư gồm người gửi, người nhận, tiêu đề, nội dung rồi đưa cho máy chủ thư. Chờ tối đa 5
# giây.
def send_email(to: str, subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["From"] = settings.mail_from
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=5) as smtp:
        smtp.send_message(msg)


def _try_send(to: str, subject: str, body: str) -> bool:
    """Thử gửi thư. Máy chủ thư hỏng thì chỉ ghi cảnh báo và trả về False, không làm hỏng việc đăng
    ký.
    """
    try:
        send_email(to, subject, body)
        return True
    # OSError gồm các lỗi mạng như không kết nối được hoặc không tìm thấy tên máy.
    except (OSError, smtplib.SMTPException) as exc:
        logger.warning("Khong gui duoc email '%s': %s", subject, type(exc).__name__)
        return False


# Thư xác nhận email. raw_token là mã bí mật được đặt trong đường dẫn.
def send_verification(username: str, email: str, raw_token: str) -> bool:
    link = f"{settings.app_base_url}/verify-email.html?token={raw_token}"
    hours = settings.verify_token_minutes // 60
    body = (
        f"Xin chào {username},\n\n"
        f"Cảm ơn bạn đã đăng ký Local Docs. Bấm vào link dưới đây để xác nhận email (hiệu lực {hours} giờ):\n\n"
        f"{link}\n\n"
        "Nếu bạn không đăng ký tài khoản, hãy bỏ qua email này.\n"
    )
    return _try_send(email, "Xác nhận email — Local Docs", body)


# Thư chứa đường dẫn đặt lại mật khẩu.
def send_password_reset(username: str, email: str, raw_token: str) -> bool:
    link = f"{settings.app_base_url}/reset-password.html?token={raw_token}"
    body = (
        f"Xin chào {username},\n\n"
        f"Có người vừa yêu cầu đặt lại mật khẩu cho tài khoản của bạn. "
        f"Bấm vào link dưới đây để đặt mật khẩu mới "
        f"(hiệu lực {settings.reset_token_minutes} phút, dùng được 1 lần):\n\n"
        f"{link}\n\n"
        "Nếu KHÔNG phải bạn yêu cầu, hãy bỏ qua email này — mật khẩu hiện tại của bạn vẫn giữ nguyên.\n"
    )
    return _try_send(email, "Đặt lại mật khẩu — Local Docs", body)


# Thư báo mật khẩu vừa được đổi, để chủ tài khoản biết nếu không phải mình làm.
def send_password_changed(username: str, email: str) -> bool:
    body = (
        f"Xin chào {username},\n\n"
        "Mật khẩu tài khoản Local Docs của bạn vừa được thay đổi.\n"
        'Nếu không phải bạn thực hiện, hãy dùng chức năng "Quên mật khẩu" ngay để lấy lại tài khoản.\n'
    )
    return _try_send(email, "Mật khẩu của bạn vừa được thay đổi — Local Docs", body)
