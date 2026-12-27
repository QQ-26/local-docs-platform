# Hai địa chỉ để hỏi thăm sức khỏe của dịch vụ.
# - /health/live hỏi: chương trình còn sống không? Docker dùng để quyết định có khởi động lại không.
# - /health/ready hỏi: đã sẵn sàng phục vụ chưa? Có kiểm tra cả cơ sở dữ liệu.
#
# Vì sao tách hai câu hỏi: cơ sở dữ liệu hỏng thì khởi động lại auth-service cũng vô ích. Khi đó live
# vẫn trả 200 để Docker không khởi động lại oan, còn ready trả 503 để báo chưa phục vụ được.

import socket
import time

from fastapi import APIRouter
from fastapi.responses import JSONResponse
from sqlalchemy import text

from app.config import settings
from app.database import engine

router = APIRouter(tags=["health"])
# Ghi lại lúc khởi động để tính đã chạy được bao lâu.
_STARTED_AT = time.time()


# Thông tin chung. instance là tên của container đang trả lời, nhờ nó thấy được Nginx chia việc cho
# bản nào.
def _base_info() -> dict:
    return {
        "service": settings.service_name,
        "instance": socket.gethostname(),
        "uptime_seconds": int(time.time() - _STARTED_AT),
    }


@router.get("/health/live")
def live():
    """LIVENESS: chương trình còn trả lời được không? Không kiểm tra thành phần bên ngoài."""
    return {"status": "alive", **_base_info()}


# Thử chạy câu lệnh đơn giản nhất là SELECT 1 và đo xem mất bao lâu. Lỗi thì ghi nhận là down chứ
# không làm hỏng chương trình.
def check_database() -> dict:
    t0 = time.perf_counter()
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        return {"status": "up", "latency_ms": round((time.perf_counter() - t0) * 1000, 1)}
    except Exception as exc:
        return {"status": "down", "error": type(exc).__name__}


@router.get("/health/ready")
def ready():
    """READINESS: có nên gửi yêu cầu vào đây không? Kiểm tra PostgreSQL."""
    # Mọi thành phần đều up thì trả 200, chỉ một cái hỏng là trả 503.
    deps = {"database": check_database()}
    ok = all(d["status"] == "up" for d in deps.values())
    body = {"status": "ready" if ok else "not_ready", **_base_info(), "dependencies": deps}
    return JSONResponse(body, status_code=200 if ok else 503)
