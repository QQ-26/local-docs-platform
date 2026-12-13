"""Cấu hình file-service — đọc từ biến môi trường."""

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    service_name: str = "file-service"
    database_url: str
    # JWT: chỉ cần đủ để KIỂM TRA token (không phát hành token)
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    jwt_issuer: str = "auth-service"
    # MinIO
    minio_root_user: str
    minio_root_password: str
    minio_bucket: str = "documents"
    minio_internal_endpoint: str = "http://minio:9000"
    minio_public_endpoint: str = "http://localhost:9000"
    minio_url_expire_seconds: int = 900
    # Ứng dụng
    max_upload_mb: int = 50
    root_path: str = ""
    enable_debug_endpoints: bool = False
    log_level: str = "INFO"


settings = Settings()
