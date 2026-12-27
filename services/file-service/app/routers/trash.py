# Các địa chỉ API về thùng rác: xem, khôi phục, xóa vĩnh viễn, dọn sạch.
#
# Khi người dùng bấm Xóa, files.py chỉ đổi trạng thái tài liệu thành trashed. Tệp vẫn nằm trong kho
# MinIO nên lấy lại được. Chỉ các hàm xóa vĩnh viễn ở tệp này mới xóa tệp thật.

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import select
from sqlalchemy.orm import Session

# Import cả tệp storage thay vì từng hàm, để bài kiểm thử thay được kho thật bằng kho giả.
from app import storage
from app.config import settings
from app.database import get_db
from app.deps import get_current_user_id
from app.models import Document
from app.schemas import DocumentOut, DownloadOut, TrashedDocumentOut

router = APIRouter(prefix="/trash", tags=["trash"])


# Lấy một tài liệu trong thùng rác và kiểm tra đúng chủ. Của người khác hay chưa bị xóa đều trả 404.
def _get_trashed_document(db: Session, doc_id: int, user_id: int) -> Document:
    doc = db.get(Document, doc_id)
    if doc is None or doc.owner_id != user_id or doc.status != "trashed":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy tài liệu trong thùng rác")
    return doc


def _delete_forever(db: Session, doc: Document) -> None:
    """Xóa thật ở cả hai nơi, kho tệp trước, cơ sở dữ liệu sau."""
    doc.status = "deleting"
    db.commit()
    try:
        storage.delete_object(doc.object_key)
    except Exception as exc:
        # Kho lỗi thì đưa tài liệu về lại thùng rác để người dùng thử lại sau.
        doc.status = "trashed"
        db.commit()
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Không xóa được file trong kho lưu trữ") from exc
    # Các đường dẫn chia sẻ của tài liệu tự mất theo, nhờ khóa ngoại CASCADE.
    db.delete(doc)
    db.commit()


# ---- Xem thùng rác, tài liệu mới xóa xếp trước ----
@router.get("/", response_model=list[TrashedDocumentOut])
def list_trash(user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    return db.scalars(
        select(Document)
        .where(Document.owner_id == user_id, Document.status == "trashed")
        .order_by(Document.deleted_at.desc(), Document.id.desc())
    ).all()


# ---- Xem trước ----
# Đưa đường dẫn có chữ ký để trình duyệt vẽ hình xem trước, giúp người dùng nhận ra tài liệu cần khôi phục.
@router.get("/{doc_id}/download", response_model=DownloadOut)
def preview_trashed(doc_id: int, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    doc = _get_trashed_document(db, doc_id, user_id)
    url = storage.presigned_download_url(doc.object_key, doc.original_name)
    return DownloadOut(download_url=url, expires_in=settings.minio_url_expire_seconds)


# ---- Khôi phục ----
@router.post("/{doc_id}/restore", response_model=DocumentOut)
def restore_document(doc_id: int, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    doc = _get_trashed_document(db, doc_id, user_id)
    # Tài liệu về đúng thư mục cũ. Thư mục cũ đã bị xóa thì folder_id đang trống, tức là về thư mục gốc.
    doc.status = "ready"
    doc.deleted_at = None
    db.commit()
    db.refresh(doc)
    return doc


# ---- Xóa vĩnh viễn một tài liệu ----
@router.delete("/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_forever(doc_id: int, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    _delete_forever(db, _get_trashed_document(db, doc_id, user_id))
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---- Dọn sạch thùng rác ----
@router.delete("/", status_code=status.HTTP_204_NO_CONTENT)
def empty_trash(user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    # Xóa lần lượt từng tài liệu. Kho lỗi giữa chừng thì dừng lại, phần chưa xóa vẫn còn trong thùng rác.
    for doc in db.scalars(select(Document).where(Document.owner_id == user_id, Document.status == "trashed")).all():
        _delete_forever(db, doc)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
