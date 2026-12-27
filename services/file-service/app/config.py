"""Nơi gom mọi cấu hình của file-service.

Giá trị được đọc từ biến môi trường do docker-compose.yml truyền vào.
"""

from pydantic_settings import BaseSettings, SettingsConfigDict


# Dòng nào không có giá trị mặc định thì bắt buộc phải cung cấp, thiếu là chương trình báo lỗi ngay
# khi bật.
class Settings(BaseSettings):
    model_config = SettingsConfigDict(extra="ignore")

    service_name: str = "file-service"
    database_url: str
    # Dịch vụ này chỉ soát vé đăng nhập chứ không phát vé. Chìa khóa phải giống hệt bên auth-service.
    jwt_secret: str
    jwt_algorithm: str = "HS256"
    jwt_issuer: str = "auth-service"
    # Tài khoản kho tệp và hai địa chỉ của kho. Địa chỉ internal dùng trong mạng Docker, địa chỉ
    # public dùng cho trình duyệt.
    minio_root_user: str
    minio_root_password: str
    minio_bucket: str = "documents"
    minio_internal_endpoint: str = "http://minio:9000"
    minio_public_endpoint: str = "http://localhost:9000"
    # Vùng đặt kho, được tính vào chữ ký. MinIO không kiểm tra, S3 thật thì phải ghi đúng.
    minio_region: str = "us-east-1"
    # Đường dẫn tải tệp có hạn 900 giây, tức 15 phút.
    minio_url_expire_seconds: int = 900
    # Dung lượng tối đa của một tệp.
    max_upload_mb: int = 50
    # Tổng dung lượng mỗi người được dùng, 5120 MB tức 5 GB.
    storage_quota_mb: int = 5120
    root_path: str = ""
    enable_debug_endpoints: bool = False
    log_level: str = "INFO"


# Tạo sẵn một đối tượng cấu hình để các tệp khác dùng chung.
settings = Settings()
