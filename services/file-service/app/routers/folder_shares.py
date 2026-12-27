"""Các địa chỉ API về chia sẻ cả thư mục.

Dùng chung bảng shares và trang share.html với chia sẻ tài liệu, chỉ khác là đường dẫn trỏ tới một
thư mục. Người nhận xem được mọi tài liệu và thư mục con bên trong, kể cả những thứ chủ thêm vào
sau này, nhưng chỉ được tải xuống chứ không sửa, không xóa được.
"""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

# Import cả tệp storage để bài kiểm thử thay được kho thật bằng kho giả.
from app import storage
from app.config import settings
from app.database import get_db
from app.deps import CurrentUser, get_current_user, get_current_user_id
from app.models import Document, Folder, Share, ShareRecipient
from app.routers.folders import folder_contents, get_owned_folder
from app.routers.shares import LINK_INVALID, link_active, new_share, received_by
from app.schemas import DownloadOut, FolderContents, ShareCreate, ShareCreated

router = APIRouter(tags=["shares"])


def shared_folder_tree(user_id: int):
    """Mọi thư mục mà người này được xem, mỗi dòng gồm mã đường dẫn và mã thư mục.

    Bắt đầu từ các thư mục được chia sẻ trực tiếp, rồi lần xuống thư mục con, con của con, cho tới hết.
    Kiểu truy vấn tự gọi lại chính nó như vậy tên là CTE đệ quy.
    """
    tree = (
        select(Share.id.label("share_id"), Share.folder_id.label("folder_id"))
        .join(ShareRecipient, ShareRecipient.share_id == Share.id)
        .where(*received_by(user_id), Share.folder_id.is_not(None), *link_active())
        .cte("shared_folder_tree", recursive=True)
    )
    return tree.union_all(select(tree.c.share_id, Folder.id).where(Folder.parent_id == tree.c.folder_id))


def check_folder_access(db: Session, share_id: int, folder_id: int, user_id: int) -> None:
    """Thư mục phải nằm trong đường dẫn mà người này đã mở và còn hiệu lực, không thì báo 404."""
    tree = shared_folder_tree(user_id)
    if db.execute(select(tree).where(tree.c.share_id == share_id, tree.c.folder_id == folder_id)).first() is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, LINK_INVALID)


# ---- Phía người chia sẻ ----
@router.post("/folders/{folder_id}/share", response_model=ShareCreated, status_code=status.HTTP_201_CREATED)
def share_folder(
    folder_id: int, body: ShareCreate, user: CurrentUser = Depends(get_current_user), db: Session = Depends(get_db)
):
    folder = get_owned_folder(db, folder_id, user.id)
    return new_share(db, user, body.expires_days, folder_id=folder.id)


@router.delete("/folders/{folder_id}/share", status_code=status.HTTP_204_NO_CONTENT)
def stop_sharing_folder(folder_id: int, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    folder = get_owned_folder(db, folder_id, user_id)
    db.execute(
        update(Share).where(Share.folder_id == folder.id, Share.revoked_at.is_(None)).values(revoked_at=func.now())
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


# ---- Phía người nhận: liệt kê một thư mục được chia sẻ, hoặc thư mục con của nó, để tải cả thư mục ----
@router.get("/shared/{share_id}/folders/{folder_id}/contents", response_model=FolderContents)
def list_shared_folder_contents(
    share_id: int, folder_id: int, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)
):
    check_folder_access(db, share_id, folder_id, user_id)
    return folder_contents(db, db.get(Folder, folder_id))


# ---- Phía người nhận: tải một tài liệu nằm trong thư mục được chia sẻ ----
@router.get("/shared/{share_id}/files/{doc_id}/download", response_model=DownloadOut)
def download_from_shared_folder(
    share_id: int, doc_id: int, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)
):
    doc = db.get(Document, doc_id)
    if doc is None or doc.status != "ready" or doc.folder_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, LINK_INVALID)
    check_folder_access(db, share_id, doc.folder_id, user_id)
    url = storage.presigned_download_url(doc.object_key, doc.original_name)
    return DownloadOut(download_url=url, expires_in=settings.minio_url_expire_seconds)
