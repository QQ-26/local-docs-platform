from fastapi import FastAPI
from prometheus_fastapi_instrumentator import Instrumentator  # Tuần 5 Ngày 4: metrics cho Prometheus

from app.config import settings
from app.logging_mw import register_middleware, setup_logging
from app.routers import debug, files, folders, health, shares

setup_logging()

app = FastAPI(
    title="file-service",
    version="1.0.0",
    description="Microservice tài liệu: upload, danh sách, tìm kiếm & lọc, thư mục, presigned URL, xóa, chia sẻ",
    root_path=settings.root_path,
)
register_middleware(app)
app.include_router(health.router)
app.include_router(files.router)
app.include_router(shares.router)  # v3.2: chia sẻ qua đường dẫn
app.include_router(folders.router)  # v3.3 — Ngày 11: thư mục

if settings.enable_debug_endpoints:
    app.include_router(debug.router)


# Tuần 5 Ngày 4: công bố /metrics (Prometheus kéo dữ liệu trực tiếp trong mạng backend)
Instrumentator().instrument(app).expose(app, endpoint="/metrics", include_in_schema=False)
