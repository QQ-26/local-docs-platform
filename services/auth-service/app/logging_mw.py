"""Log có cấu trúc (JSON) + request_id + bắt lỗi chưa xử lý."""
import json
import logging
import time
import uuid
from datetime import datetime, timezone

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.config import settings

logger = logging.getLogger("app")
SKIP_PATHS = {"/metrics"}  # Prometheus gọi 15 giây/lần — không cần ghi log


def setup_logging() -> None:
    logging.basicConfig(level=settings.log_level.upper(), format="%(message)s")


def log_json(level: int, **fields) -> None:
    record = {
        "time": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "level": logging.getLevelName(level),
        "service": settings.service_name,
        **fields,
    }
    logger.log(level, json.dumps(record, ensure_ascii=False))


def register_middleware(app: FastAPI) -> None:
    @app.middleware("http")
    async def access_log(request: Request, call_next):
        # Nhận mã theo dõi từ Nginx (header X-Request-ID); gọi trực tiếp thì tự sinh
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        t0 = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception:
            # Lỗi không lường trước: ghi traceback vào LOG, trả 500 gọn gàng cho client (không lộ chi tiết)
            logger.exception("unhandled error request_id=%s", request_id)
            response = JSONResponse(
                status_code=500, content={"detail": "Lỗi máy chủ nội bộ", "request_id": request_id}
            )
        response.headers["X-Request-ID"] = request_id
        if request.url.path not in SKIP_PATHS:
            log_json(
                logging.INFO,
                request_id=request_id,
                method=request.method,
                path=request.url.path,
                status=response.status_code,
                duration_ms=round((time.perf_counter() - t0) * 1000, 1),
            )
        return response
