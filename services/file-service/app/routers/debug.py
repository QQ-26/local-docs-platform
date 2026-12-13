"""Endpoint MÔ PHỎNG SỰ CỐ — chỉ được gắn vào app khi ENABLE_DEBUG_ENDPOINTS=true."""

import logging
import os
import time

from fastapi import APIRouter

router = APIRouter(prefix="/debug", tags=["debug (chỉ dùng để demo)"])
logger = logging.getLogger("app")


@router.get("/crash")
def crash():
    """Tiến trình thoát ngay (mô phỏng crash) → restart policy khởi động lại container."""
    logger.warning("DEBUG: /debug/crash - tien trinh se thoat voi ma 1")
    os._exit(1)


@router.get("/hang")
async def hang():
    """Mô phỏng treo/deadlock.

    time.sleep() là lệnh CHẶN; gọi bên trong hàm async sẽ làm đứng toàn bộ vòng lặp sự kiện của uvicorn:
    mọi request khác (kể cả /health/live) không được xử lý → healthcheck thất bại → 'unhealthy' → autoheal restart.
    """
    logger.warning("DEBUG: /debug/hang - tien trinh se treo")
    time.sleep(3600)
    return {"status": "unreachable"}
