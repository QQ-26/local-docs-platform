import socket
import time

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app import storage
from app.config import settings
from app.database import engine

router = APIRouter(tags=["health"])
_STARTED_AT = time.time()


def _base_info() -> dict:
    return {
        "service": settings.service_name,
        "instance": socket.gethostname(),
        "uptime_seconds": int(time.time() - _STARTED_AT),
    }


@router.get("/health/live")
def live():
    """LIVENESS: không kiểm tra phụ thuộc bên ngoài."""
    return {"status": "alive", **_base_info()}


def check_database() -> dict:
    t0 = time.perf_counter()
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "up", "latency_ms": round((time.perf_counter() - t0) * 1000, 1)}
    except Exception as exc:
        return {"status": "down", "error": type(exc).__name__}


def check_storage() -> dict:
    t0 = time.perf_counter()
    if storage.storage_is_ready():
        return {"status": "up", "latency_ms": round((time.perf_counter() - t0) * 1000, 1)}
    return {"status": "down"}


@router.get("/health/ready")
def ready():
    """READINESS: file-service cần CẢ PostgreSQL lẫn MinIO."""
    deps = {"database": check_database(), "storage": check_storage()}
    ok = all(d["status"] == "up" for d in deps.values())
    body = {"status": "ready" if ok else "not_ready", **_base_info(), "dependencies": deps}
    return JSONResponse(body, status_code=200 if ok else 503)
