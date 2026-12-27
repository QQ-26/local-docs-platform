# Điểm bắt đầu của auth-service, dịch vụ lo việc tài khoản. Tệp này tạo ứng dụng rồi gắn các nhóm địa
# chỉ API vào. Uvicorn chạy tệp này khi container khởi động.

from fastapi import FastAPI
from prometheus_fastapi_instrumentator import Instrumentator

from app.config import settings
from app.logging_mw import register_middleware, setup_logging
from app.routers import auth, debug, health

# Bật ghi nhật ký trước tiên.
setup_logging()

# Tạo ứng dụng. Các dòng chữ bên trong hiện trên trang tài liệu API tại
# http://localhost:8088/api/auth/docs
app = FastAPI(
    title="auth-service",
    version="1.0.0",
    description="Microservice định danh: đăng ký, đăng nhập, phát hành JWT",
    root_path=settings.root_path,
)
# Gắn lớp ghi nhật ký, rồi gắn hai nhóm địa chỉ: kiểm tra sức khỏe và tài khoản.
register_middleware(app)
app.include_router(health.router)
app.include_router(auth.router)

# Chỉ gắn các địa chỉ giả lập sự cố khi ENABLE_DEBUG_ENDPOINTS=true.
if settings.enable_debug_endpoints:
    app.include_router(debug.router)

# Mở địa chỉ /metrics để Prometheus vào đọc số liệu. Không hiện địa chỉ này trên trang tài liệu API.
Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)
