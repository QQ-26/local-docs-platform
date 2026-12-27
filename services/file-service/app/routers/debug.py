"""Hai địa chỉ cố tình làm hỏng dịch vụ để demo khả năng tự phục hồi.

Chỉ tồn tại khi ENABLE_DEBUG_ENDPOINTS=true. Khi chạy thật phải tắt.
"""

import logging
import os
import time

from fastapi import APIRouter

router = APIRouter(prefix="/debug", tags=["debug (chỉ dùng để demo)"])
logger = logging.getLogger("app")


@router.get("/crash")
def crash():
    """Giả lập chương trình chết: thoát ngay lập tức. Docker thấy container dừng nên tự bật lại."""
    logger.warning("DEBUG: /debug/crash - tien trinh se thoat voi ma 1")
    os._exit(1)


@router.get("/hang")
async def hang():
    """Giả lập chương trình bị treo: đứng yên một giờ. Mọi yêu cầu khác, kể cả kiểm tra sức khỏe, đều
    không được trả lời. Docker đánh dấu unhealthy, sau đó autoheal khởi động lại container.
    """
    logger.warning("DEBUG: /debug/hang - tien trinh se treo")
    # Lệnh ngủ này chặn cả chương trình vì được gọi bên trong hàm async, nơi mọi yêu cầu dùng chung
    # một luồng.
    time.sleep(3600)
    return {"status": "unreachable"}
