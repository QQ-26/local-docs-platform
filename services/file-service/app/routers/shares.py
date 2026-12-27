"""Các địa chỉ API về chia sẻ tài liệu bằng đường dẫn.

Đường dẫn chia sẻ có dạng http://localhost:8088/share.html#ma-bi-mat. Phần sau dấu # không bao
giờ được trình duyệt gửi lên máy chủ, nên mã không lọt vào nhật ký của Nginx. Trang share.html
đọc mã đó rồi gửi trong thân của yêu cầu.

Người nhận phải đăng nhập mới mở được. Mở lần đầu thì được ghi vào bảng share_recipients, từ đó
tài liệu hiện trong mục Được chia sẻ với tôi.

Ngừng chia sẻ, hết hạn hoặc xóa tài liệu thì mọi người nhận mất quyền ngay. Ngừng với riêng một người
thì xem tệp recipients.py.
"""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import delete, func, or_, select, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.orm import Session

# Import cả tệp storage để bài kiểm thử thay được kho thật bằng kho giả.
from app import storage
from app.config import settings
from app.database import get_db
from app.deps import CurrentUser, get_current_user, get_current_user_id
from app.models import Document, Folder, Share, ShareRecipient
from app.routers.files import _get_owned_document
from app.schemas import DownloadOut, ShareCreate, ShareCreated, SharedDocumentOut, ShareOpen

router = APIRouter(tags=["shares"])

# Dùng chung một câu cho mọi lý do, để người lạ không biết đường dẫn sai vì lý do gì.
LINK_INVALID = "Đường dẫn không hợp lệ, đã hết hạn hoặc đã bị ngừng chia sẻ"


# Băm mã chia sẻ bằng SHA-256.
def _hash(raw: str) -> str:
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


# Đường dẫn còn hiệu lực khi chưa ngừng chia sẻ và chưa hết hạn.
def link_active():
    return (Share.revoked_at.is_(None), Share.expires_at > func.now())


# Người này đã mở đường dẫn và không bị chủ ngừng chia sẻ riêng.
def received_by(user_id: int):
    return (ShareRecipient.recipient_id == user_id, ShareRecipient.blocked_at.is_(None))


def _active():
    """Ba điều kiện để đường dẫn tới một tài liệu còn dùng được: chưa ngừng chia sẻ, chưa hết hạn, tài
    liệu còn sẵn sàng.
    """
    return (*link_active(), Document.status == "ready")


def new_share(db: Session, user: CurrentUser, expires_days: int, **target) -> ShareCreated:
    """Tạo đường dẫn mới. target là document_id hoặc folder_id của thứ được chia sẻ."""
    # Tạo mã ngẫu nhiên 256 bit. Cơ sở dữ liệu lưu bản băm, mã gốc chỉ trả về một lần ở cuối hàm.
    raw = secrets.token_urlsafe(32)
    share = Share(
        **target,
        owner_username=user.username,
        token_hash=_hash(raw),
        expires_at=datetime.now(timezone.utc) + timedelta(days=expires_days),
    )
    db.add(share)
    db.commit()
    db.refresh(share)
    return ShareCreated(token=raw, expires_at=share.expires_at)


# Ghép thông tin đường dẫn và tài liệu, hoặc thư mục, thành khuôn trả về.
def _out(
    share: Share, target: Document | Folder, received_at: datetime | None = None, is_owner: bool = False
) -> SharedDocumentOut:
    is_folder = isinstance(target, Folder)
    return SharedDocumentOut(
        share_id=share.id,
        kind="folder" if is_folder else "document",
        original_name=target.name if is_folder else target.original_name,
        size_bytes=0 if is_folder else target.size_bytes,
        content_type="" if is_folder else target.content_type,
        owner_username=share.owner_username,
        expires_at=share.expires_at,
        received_at=received_at,
        is_owner=is_owner,
    )


# ---- Phía người chia sẻ: tạo đường dẫn ----
@router.post("/{doc_id}/share", response_model=ShareCreated, status_code=status.HTTP_201_CREATED)
def create_share(
    doc_id: int,
    body: ShareCreate,
    user: CurrentUser = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Chỉ chủ tài liệu mới tạo được đường dẫn, người khác nhận 404.
    doc = _get_owned_document(db, doc_id, user.id)
    return new_share(db, user, body.expires_days, document_id=doc.id)


@router.delete("/{doc_id}/share", status_code=status.HTTP_204_NO_CONTENT)
def stop_sharing(doc_id: int, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    """Ngừng chia sẻ: hủy mọi đường dẫn của tài liệu, người nhận mất quyền ngay."""
    doc = _get_owned_document(db, doc_id, user_id)
    db.execute(
        update(Share).where(Share.document_id == doc.id, Share.revoked_at.is_(None)).values(revoked_at=func.now())
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---- Phía người nhận: mở đường dẫn ----
@router.post("/shared/open", response_model=SharedDocumentOut)
def open_share(body: ShareOpen, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)):
    # Băm mã người nhận gửi lên rồi tìm đường dẫn khớp và còn hiệu lực. Không có thì báo 404.
    # Đường dẫn trỏ tới tài liệu hoặc thư mục nên ghép với cả hai bảng, bên nào không có thì để trống.
    row = db.execute(
        select(Share, Document, Folder)
        .outerjoin(Document, Document.id == Share.document_id)
        .outerjoin(Folder, Folder.id == Share.folder_id)
        .where(
            Share.token_hash == _hash(body.token),
            *link_active(),
            or_(Document.status == "ready", Folder.id.is_not(None)),
        )
    ).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, LINK_INVALID)
    share, target = row[0], row[1] or row[2]
    # Chủ tự mở đường dẫn của mình thì không tính là người nhận.
    if target.owner_id == user.id:
        return _out(share, target, is_owner=True)
    # Người bị chủ ngừng chia sẻ thì không vào lại được, kể cả bằng đường dẫn khác của cùng thứ đó.
    same_target = Share.folder_id == target.id if share.folder_id else Share.document_id == target.id
    blocked = db.scalar(
        select(ShareRecipient.share_id)
        .join(Share, Share.id == ShareRecipient.share_id)
        .where(same_target, ShareRecipient.recipient_id == user.id, ShareRecipient.blocked_at.is_not(None))
        .limit(1)
    )
    if blocked is not None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, LINK_INVALID)
    # Ghi lại người nhận. Đã có rồi thì chỉ cập nhật tên, nên mở nhiều lần không bị trùng dòng.
    db.execute(
        insert(ShareRecipient)
        .values(share_id=share.id, recipient_id=user.id, recipient_username=user.username)
        .on_conflict_do_update(index_elements=["share_id", "recipient_id"], set_={"recipient_username": user.username})
    )
    db.commit()
    received_at = db.scalar(
        select(ShareRecipient.received_at).where(
            ShareRecipient.share_id == share.id, ShareRecipient.recipient_id == user.id
        )
    )
    return _out(share, target, received_at)


@router.get("/shared/", response_model=list[SharedDocumentOut])
def list_shared_with_me(user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    """Mục Được chia sẻ với tôi, chỉ gồm những đường dẫn còn hiệu lực."""
    # Ghép ba bảng: người nhận, đường dẫn và tài liệu.
    rows = db.execute(
        select(Share, Document, ShareRecipient.received_at)
        .join(ShareRecipient, ShareRecipient.share_id == Share.id)
        .join(Document, Document.id == Share.document_id)
        .where(*received_by(user_id), *_active())
        .order_by(ShareRecipient.received_at.desc())
        .limit(100)
    ).all()
    return [_out(share, doc, received_at) for share, doc, received_at in rows]


# Tải tài liệu được chia sẻ. Chỉ người đã từng mở đường dẫn và đường dẫn còn hiệu lực mới tải được.
@router.get("/shared/{share_id}/download", response_model=DownloadOut)
def download_shared(share_id: int, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    row = db.execute(
        select(Share, Document)
        .join(ShareRecipient, ShareRecipient.share_id == Share.id)
        .join(Document, Document.id == Share.document_id)
        .where(Share.id == share_id, *received_by(user_id), *_active())
    ).first()
    if row is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, LINK_INVALID)
    doc = row[1]
    url = storage.presigned_download_url(doc.object_key, doc.original_name)
    return DownloadOut(download_url=url, expires_in=settings.minio_url_expire_seconds)


@router.delete("/shared/{share_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_from_my_list(share_id: int, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    """Người nhận tự gỡ tài liệu khỏi danh sách của mình, không ảnh hưởng người khác."""
    result = db.execute(delete(ShareRecipient).where(ShareRecipient.share_id == share_id, *received_by(user_id)))
    db.commit()
    if result.rowcount == 0:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy tài liệu trong danh sách của bạn")
    return Response(status_code=status.HTTP_204_NO_CONTENT)
