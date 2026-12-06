"""Chia sẻ tài liệu qua đường dẫn + mục "Được chia sẻ với tôi" (v3.2 — Tuần 3, Ngày 9).

Thiết kế:
  • Đường dẫn có dạng  http://localhost:8088/share.html#<token>
    Phần sau dấu # KHÔNG được trình duyệt gửi lên máy chủ → token không lọt vào log Nginx.
    Trang share.html đọc token rồi gửi trong THÂN request POST /shared/open (thân request không bị ghi log).
  • CSDL chỉ lưu SHA-256 của token (giống auth.tokens) → lộ CSDL cũng không dùng được đường dẫn.
  • Người mở PHẢI đăng nhập. Lần đầu mở → ghi vào share_recipients → tài liệu hiện trong "Được chia sẻ với tôi".
  • Ngừng chia sẻ / hết hạn / tài liệu bị xóa → MỌI người nhận mất quyền truy cập ngay.
  • Tên người chia sẻ lấy từ JWT lúc tạo đường dẫn → file-service vẫn KHÔNG gọi sang auth-service.
"""
import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import delete, func, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

# ⚠️ Import CẢ MODULE storage để test thay được bằng bản giả (giống routers/files.py)
from app import storage
from app.config import settings
from app.database import get_db
from app.deps import CurrentUser, get_current_user, get_current_user_id
from app.models import Document, Share, ShareRecipient
from app.routers.files import _get_owned_document
from app.schemas import DownloadOut, ShareCreate, ShareCreated, SharedDocumentOut, ShareOpen

router = APIRouter(tags=["shares"])

LINK_INVALID = "Đường dẫn không hợp lệ, đã hết hạn hoặc đã bị ngừng chia sẻ"


def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _active():
    """Điều kiện để một đường dẫn còn dùng được."""
    return (Share.revoked_at.is_(None), Share.expires_at > func.now(), Document.status == "ready")


def _out(share: Share, doc: Document, received_at: datetime | None = None, is_owner: bool = False) -> SharedDocumentOut:
    return SharedDocumentOut(
        share_id=share.id,
        original_name=doc.original_name,
        size_bytes=doc.size_bytes,
        content_type=doc.content_type,
        owner_username=share.owner_username,
        expires_at=share.expires_at,
        received_at=received_at,
        is_owner=is_owner,
    )


# ───────────────────────── Phía người chia sẻ ─────────────────────────
@router.post("/{doc_id}/share", response_model=ShareCreated, status_code=status.HTTP_201_CREATED)
def create_share(
    doc_id: int,
    body: ShareCreate,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    doc = _get_owned_document(db, doc_id, user.id)  # chỉ CHỦ tài liệu tạo được đường dẫn (người khác → 404)
    raw = secrets.token_urlsafe(32)  # 256 bit ngẫu nhiên — không đoán được
    share = Share(
        document_id=doc.id,
        owner_username=user.username,
        token_hash=_hash(raw),
        expires_at=datetime.now(timezone.utc) + timedelta(days=body.expires_days),
    )
    db.add(share)
    db.commit()
    db.refresh(share)
    return ShareCreated(token=raw, expires_at=share.expires_at)


@router.delete("/{doc_id}/share", status_code=status.HTTP_204_NO_CONTENT)
def stop_sharing(doc_id: int, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    """Ngừng chia sẻ: vô hiệu hóa MỌI đường dẫn của tài liệu → người nhận mất quyền ngay."""
    doc = _get_owned_document(db, doc_id, user_id)
    db.execute(
        update(Share).where(Share.document_id == doc.id, Share.revoked_at.is_(None)).values(revoked_at=func.now())
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ───────────────────────── Phía người nhận ─────────────────────────
@router.post("/shared/open", response_model=SharedDocumentOut)
def open_share(body: ShareOpen, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    row = db.execute(
        select(Share, Document)
        .join(Document, Document.id == Share.document_id)
        .where(Share.token_hash == _hash(body.token), *_active())
    ).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, LINK_INVALID)
    share, doc = row
    if doc.owner_id == user.id:  # chủ tài liệu tự mở đường dẫn của mình → không ghi thành "người nhận"
        return _out(share, doc, is_owner=True)
    # Mở lại lần 2, lần 3… không tạo bản ghi trùng (ON CONFLICT DO NOTHING của PostgreSQL)
    db.execute(
        insert(ShareRecipient).values(share_id=share.id, recipient_id=user.id).on_conflict_do_nothing()
    )
    db.commit()
    received_at = db.scalar(
        select(ShareRecipient.received_at).where(
            ShareRecipient.share_id == share.id, ShareRecipient.recipient_id == user.id
        )
    )
    return _out(share, doc, received_at)


@router.get("/shared/", response_model=list[SharedDocumentOut])
def list_shared_with_me(user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    """Mục "Được chia sẻ với tôi": chỉ những đường dẫn CÒN hiệu lực."""
    rows = db.execute(
        select(Share, Document, ShareRecipient.received_at)
        .join(ShareRecipient, ShareRecipient.share_id == Share.id)
        .join(Document, Document.id == Share.document_id)
        .where(ShareRecipient.recipient_id == user_id, *_active())
        .order_by(ShareRecipient.received_at.desc())
        .limit(100)
    ).all()
    return [_out(share, doc, received_at) for share, doc, received_at in rows]


@router.get("/shared/{share_id}/download", response_model=DownloadOut)
def download_shared(share_id: int, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    row = db.execute(
        select(Share, Document)
        .join(ShareRecipient, ShareRecipient.share_id == Share.id)
        .join(Document, Document.id == Share.document_id)
        .where(Share.id == share_id, ShareRecipient.recipient_id == user_id, *_active())
    ).first()
    if row is None:  # không phải người nhận, hoặc đường dẫn đã hết hiệu lực → 404 như nhau
        raise HTTPException(status.HTTP_404_NOT_FOUND, LINK_INVALID)
    doc = row[1]
    url = storage.presigned_download_url(doc.object_key, doc.original_name)
    return DownloadOut(download_url=url, expires_in=settings.minio_url_expire_seconds)


@router.delete("/shared/{share_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_from_my_list(share_id: int, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    """Người nhận tự gỡ tài liệu khỏi danh sách của mình (không ảnh hưởng người khác)."""
    result = db.execute(
        delete(ShareRecipient).where(ShareRecipient.share_id == share_id, ShareRecipient.recipient_id == user_id)
    )
    db.commit()
    if result.rowcount == 0:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy tài liệu trong danh sách của bạn")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
