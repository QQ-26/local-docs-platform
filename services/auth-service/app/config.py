# Nơi gom mọi cấu hình của auth-service. Giá trị được đọc từ biến môi trường do docker-compose.yml
# truyền vào. Biến DATABASE_URL trong .env tương ứng với database_url ở đây.

from pydantic_settings import BaseSettings, SettingsConfigDict


# Mỗi dòng gồm tên, kiểu dữ liệu và giá trị mặc định. str là chữ, int là số nguyên, bool là đúng hoặc
# sai. Dòng nào không có giá trị mặc định thì bắt buộc phải cung cấp, thiếu là chương trình báo lỗi
# ngay khi bật.
class Settings(BaseSettings):
    # Bỏ qua các biến môi trường không liên quan.
    model_config = SettingsConfigDict(extra="ignore")

    service_name: str = "auth-service"
    database_url: str
    # Bốn dòng về vé đăng nhập: chìa khóa, cách đóng dấu, số phút hiệu lực, tên nơi phát vé.
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60
    jwt_issuer: str = "auth-service"
    # Phần đường dẫn mà Nginx đã cắt, khi chạy thật là /api/auth.
    root_path: str = ""
    # Mặc định tắt các địa chỉ giả lập sự cố cho an toàn.
    enable_debug_endpoints: bool = False
    log_level: str = "INFO"
    # Cấu hình gửi email. Chạy trên máy cá nhân thì dùng Mailpit, chạy thật thì đổi sang dịch vụ gửi
    # thư khác mà không phải sửa mã.
    smtp_host: str = "mailpit"
    smtp_port: int = 1025
    mail_from: str = "Local Docs <no-reply@localdocs.local>"
    # Địa chỉ trang web, dùng để ghép đường dẫn đặt trong email.
    app_base_url: str = "http://localhost:8088"
    # Đường dẫn xác nhận email có hạn 24 giờ, đường dẫn đặt lại mật khẩu có hạn 15 phút.
    verify_token_minutes: int = 24 * 60
    reset_token_minutes: int = 15


# Tạo sẵn một đối tượng cấu hình để các tệp khác dùng chung.
settings = Settings()
