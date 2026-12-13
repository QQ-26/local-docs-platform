from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    # Tên biến môi trường không phân biệt hoa/thường: DATABASE_URL -> database_url
    model_config = SettingsConfigDict(extra="ignore")

    service_name: str = "auth-service"
    database_url: str  # bắt buộc — thiếu thì app báo lỗi ngay khi khởi động
    jwt_secret: str  # bắt buộc
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60
    jwt_issuer: str = "auth-service"
    root_path: str = ""  # "/api/auth" khi chạy sau Nginx
    enable_debug_endpoints: bool = False
    log_level: str = "INFO"
    # ── Email (Tuần 3 – Ngày 8) ── Mailpit khi chạy local; triển khai thật thì đổi sang SMTP của SES/Gmail...
    smtp_host: str = "mailpit"
    smtp_port: int = 1025
    mail_from: str = "Local Docs <no-reply@localdocs.local>"
    app_base_url: str = "http://localhost:8088"  # địa chỉ TRÌNH DUYỆT mở trang web — dùng để tạo link trong email
    verify_token_minutes: int = 24 * 60  # link xác nhận email: 24 giờ
    reset_token_minutes: int = 15  # link đặt lại mật khẩu: 15 phút


settings = Settings()
