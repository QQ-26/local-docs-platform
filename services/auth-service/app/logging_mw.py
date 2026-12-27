"""Ghi nhật ký cho mọi yêu cầu.

Mỗi yêu cầu ghi một dòng JSON gồm thời gian, địa chỉ được gọi, kết quả, thời gian xử lý và mã
theo dõi. Mã theo dõi giúp lần ra cùng một yêu cầu trong nhật ký của Nginx và của dịch vụ.
"""

import json
import logging
import time
import uuid
from datetime import datetime, timezone

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.config import settings

logger = logging.getLogger("app")
# Prometheus gọi /metrics 15 giây một lần, ghi lại chỉ làm rối nhật ký nên bỏ qua.
SKIP_PATHS = {"/metrics"}


# Đặt mức chi tiết của nhật ký theo cấu hình LOG_LEVEL.
def setup_logging() -> None:
    logging.basicConfig(level=settings.log_level.upper(), format="%(message)s")


# Ghép các thông tin thành một dòng JSON rồi in ra. Lệnh docker compose logs sẽ đọc được dòng này.
def log_json(level: int, **fields) -> None:
    record = {
        "time": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
        "level": logging.getLevelName(level),
        "service": settings.service_name,
        **fields,
    }
    logger.log(level, json.dumps(record, ensure_ascii=False))


# Middleware là lớp bao quanh mọi yêu cầu, giống bảo vệ ở cửa: ghi giờ khách vào, để khách làm việc,
# ghi giờ khách ra.
def register_middleware(app: FastAPI) -> None:
    @app.middleware("http")
    async def access_log(request: Request, call_next):
        # Dùng lại mã theo dõi do Nginx gắn vào. Không có thì tự tạo mã mới.
        request_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex
        t0 = time.perf_counter()
        try:
            # Chuyển yêu cầu cho hàm xử lý thật và chờ kết quả.
            response = await call_next(request)
        except Exception:
            # Gặp lỗi bất ngờ thì ghi chi tiết vào nhật ký cho người quản trị, còn người dùng chỉ thấy
            # câu báo lỗi chung để không lộ thông tin bên trong.
            logger.exception("unhandled error request_id=%s", request_id)
            response = JSONResponse(status_code=500, content={"detail": "Lỗi máy chủ nội bộ", "request_id": request_id})
        # Gửi kèm mã theo dõi về cho người gọi.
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
