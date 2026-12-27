# Điểm bắt đầu của file-service, dịch vụ lo việc tài liệu. Tệp này tạo ứng dụng rồi gắn các nhóm địa
# chỉ API vào.

from fastapi import FastAPI
from prometheus_fastapi_instrumentator import Instrumentator

from app.config import settings
from app.logging_mw import register_middleware, setup_logging
from app.routers import browse, debug, files, folder_shares, folders, health, recipients, shares, trash

# Bật ghi nhật ký trước tiên.
setup_logging()

# Tạo ứng dụng. Trang tài liệu API nằm tại http://localhost:8088/api/files/docs
app = FastAPI(
    title="file-service",
    version="1.0.0",
    description="Microservice tài liệu: upload, danh sách, tìm kiếm & lọc, thư mục, presigned URL, thùng rác, chia sẻ",
    root_path=settings.root_path,
)
# Gắn lớp ghi nhật ký, rồi gắn tám nhóm địa chỉ: sức khỏe, tài liệu, chia sẻ, thư mục, chia sẻ
# thư mục, người nhận, thùng rác, danh sách của trang chính.
register_middleware(app)
app.include_router(health.router)
app.include_router(files.router)
app.include_router(shares.router)
app.include_router(folders.router)
app.include_router(folder_shares.router)
app.include_router(recipients.router)
app.include_router(trash.router)
app.include_router(browse.router)

# Chỉ gắn các địa chỉ giả lập sự cố khi ENABLE_DEBUG_ENDPOINTS=true.
if settings.enable_debug_endpoints:
    app.include_router(debug.router)


# Mở địa chỉ /metrics để Prometheus vào đọc số liệu.
Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)
