from fastapi import FastAPI

# from prometheus_fastapi_instrumentator import Instrumentator  # ← Tuần 5 Ngày 4: bỏ dấu # đầu dòng
from app.config import settings
from app.logging_mw import register_middleware, setup_logging
from app.routers import auth, debug, health

setup_logging()

app = FastAPI(
    title="auth-service",
    version="1.0.0",
    description="Microservice định danh: đăng ký, đăng nhập, phát hành JWT",
    root_path=settings.root_path,  # ⭐ để Swagger chạy đúng sau gateway (/api/auth/docs)
)
register_middleware(app)
app.include_router(health.router)
app.include_router(auth.router)

if settings.enable_debug_endpoints:  # Tuần 4: endpoint mô phỏng sự cố — chỉ bật khi demo
    app.include_router(debug.router)