"""Gửi email qua SMTP (Tuần 3 – Ngày 8).

Chạy local: SMTP_HOST=mailpit — Mailpit giữ lại mọi email, xem tại http://localhost:8025.
Triển khai thật: đổi SMTP_HOST/SMTP_PORT sang dịch vụ gửi mail (Amazon SES, Gmail...), không sửa code.
"""
import logging
import smtplib
from email.message import EmailMessage

from app.config import settings

logger = logging.getLogger("app")


def send_email(to: str, subject: str, body: str) -> None:
    msg = EmailMessage()
    msg["From"] = settings.mail_from
    msg["To"] = to
    msg["Subject"] = subject
    msg.set_content(body)  # text/plain, UTF-8 → tiếng Việt có dấu hiển thị đúng
    with smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=5) as smtp:
        smtp.send_message(msg)


def _try_send(to: str, subject: str, body: str) -> bool:
    """Máy chủ mail lỗi KHÔNG được làm hỏng request (đăng ký vẫn thành công) — chỉ ghi log cảnh báo."""
    try:
        send_email(to, subject, body)
        return True
    except (OSError, smtplib.SMTPException) as exc:  # OSError gồm cả "connection refused", không phân giải được tên
        logger.warning("Khong gui duoc email '%s': %s", subject, type(exc).__name__)
        return False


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


def send_password_changed(username: str, email: str) -> bool:
    body = (
        f"Xin chào {username},\n\n"
        "Mật khẩu tài khoản Local Docs của bạn vừa được thay đổi.\n"
        "Nếu không phải bạn thực hiện, hãy dùng chức năng \"Quên mật khẩu\" ngay để lấy lại tài khoản.\n"
    )
    return _try_send(email, "Mật khẩu của bạn vừa được thay đổi — Local Docs", body)
