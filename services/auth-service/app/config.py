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


settings = Settings()