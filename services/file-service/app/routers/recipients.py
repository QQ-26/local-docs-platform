"""Các địa chỉ API để chủ quản lý từng người nhận của một tài liệu hoặc một thư mục.

Chủ xem được những tài khoản nào đã mở đường dẫn, rồi ngừng chia sẻ với riêng một người mà những
người còn lại vẫn xem bình thường.

Người bị ngừng không mở lại được bằng bất kỳ đường dẫn nào của chính tài liệu hoặc thư mục đó, kể cả
đường dẫn tạo sau này, cho tới khi chủ bấm cho phép lại.
"""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import and_, func, or_, select, update
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user_id
from app.models import Share, ShareRecipient
from app.routers.files import _get_owned_document
from app.routers.folders import get_owned_folder
from app.routers.shares import link_active
from app.schemas import RecipientOut

router = APIRouter(tags=["recipients"])


# Hai hàm sau cho biết đang nói tới các đường dẫn của tài liệu nào hoặc thư mục nào. Cả hai đều báo 404
# nếu người gọi không phải là chủ.
def _of_document(doc_id: int, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    return Share.document_id == _get_owned_document(db, doc_id, user_id).id


def _of_folder(folder_id: int, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    return Share.folder_id == get_owned_folder(db, folder_id, user_id).id


def _list(db: Session, target) -> list[RecipientOut]:
    """Mỗi tài khoản một dòng, dù người đó đã mở nhiều đường dẫn."""
    blocked_at = func.max(ShareRecipient.blocked_at)
    rows = db.execute(
        select(
            ShareRecipient.recipient_id,
            func.max(ShareRecipient.recipient_username),
            func.min(ShareRecipient.received_at),
            blocked_at,
        )
        .join(Share, Share.id == ShareRecipient.share_id)
        # Lấy người đang xem được và người đã bị ngừng. Đường dẫn hết hạn thì không còn gì để ngừng nữa.
        .where(target, or_(ShareRecipient.blocked_at.is_not(None), and_(*link_active())))
        .group_by(ShareRecipient.recipient_id)
        .order_by(func.min(ShareRecipient.received_at), ShareRecipient.recipient_id)
    ).all()
    return [
        RecipientOut(user_id=user_id, username=name, received_at=received, blocked=blocked is not None)
        for user_id, name, received, blocked in rows
    ]


def _set_blocked(db: Session, target, recipient_id: int, value) -> Response:
    """Ghi hoặc xóa thời điểm ngừng chia sẻ, trên mọi đường dẫn mà người này đã mở."""
    result = db.execute(
        update(ShareRecipient)
        .where(ShareRecipient.recipient_id == recipient_id, ShareRecipient.share_id.in_(select(Share.id).where(target)))
        .values(blocked_at=value)
    )
    db.commit()
    if result.rowcount == 0:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Tài khoản này chưa mở đường dẫn chia sẻ nào")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---- Người nhận của một tài liệu ----
@router.get("/{doc_id}/recipients", response_model=list[RecipientOut])
def list_document_recipients(target=Depends(_of_document), db: Session = Depends(get_db)):
    return _list(db, target)


# Ngừng chia sẻ với một người.
@router.delete("/{doc_id}/recipients/{recipient_id}", status_code=status.HTTP_204_NO_CONTENT)
def stop_document_recipient(recipient_id: int, target=Depends(_of_document), db: Session = Depends(get_db)):
    return _set_blocked(db, target, recipient_id, func.now())


# Cho phép người đó xem lại.
@router.post("/{doc_id}/recipients/{recipient_id}/restore", status_code=status.HTTP_204_NO_CONTENT)
def restore_document_recipient(recipient_id: int, target=Depends(_of_document), db: Session = Depends(get_db)):
    return _set_blocked(db, target, recipient_id, None)


# ---- Người nhận của một thư mục ----
@router.get("/folders/{folder_id}/recipients", response_model=list[RecipientOut])
def list_folder_recipients(target=Depends(_of_folder), db: Session = Depends(get_db)):
    return _list(db, target)


@router.delete("/folders/{folder_id}/recipients/{recipient_id}", status_code=status.HTTP_204_NO_CONTENT)
def stop_folder_recipient(recipient_id: int, target=Depends(_of_folder), db: Session = Depends(get_db)):
    return _set_blocked(db, target, recipient_id, func.now())


@router.post("/folders/{folder_id}/recipients/{recipient_id}/restore", status_code=status.HTTP_204_NO_CONTENT)
def restore_folder_recipient(recipient_id: int, target=Depends(_of_folder), db: Session = Depends(get_db)):
    return _set_blocked(db, target, recipient_id, None)
