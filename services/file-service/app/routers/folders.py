"""Thư mục (v3.3 — Tuần 3, Ngày 11).

Thư mục CHỈ là dữ liệu trong Postgres: mỗi tài liệu có cột folder_id trỏ tới thư mục chứa nó.
Object trong MinIO vẫn đặt tên phẳng u{owner}/{uuid}.pdf → đổi tên thư mục hay chuyển tài liệu
sang thư mục khác chỉ là sửa 1 dòng trong CSDL, không phải chép file nào.
"""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import exists, func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user_id
from app.models import Document, Folder
from app.schemas import FolderCreate, FolderOut, FolderRename

router = APIRouter(prefix="/folders", tags=["folders"])

MAX_DEPTH = 5  # tối đa 5 cấp lồng nhau — đủ dùng, và chặn cây sâu vô hạn
MAX_FOLDERS = 500  # GET /folders/ trả TOÀN BỘ thư mục trong 1 lần → cần giới hạn số lượng


def get_owned_folder(db: Session, folder_id: int, user_id: int) -> Folder:
    folder = db.get(Folder, folder_id)
    # ⭐ Giống tài liệu: "không tồn tại" và "của người khác" đều trả 404 (chống IDOR)
    if folder is None or folder.owner_id != user_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy thư mục")
    return folder


def _depth(db: Session, folder: Folder) -> int:
    """Số cấp tính từ gốc: thư mục nằm ở gốc = 1.

    Vòng lặp chắc chắn dừng vì API KHÔNG cho chuyển thư mục → không thể tạo vòng (A trong B, B trong A).
    """
    depth = 1
    while folder.parent_id is not None:
        folder = db.get(Folder, folder.parent_id)
        depth += 1
    return depth


def _commit_or_409(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        # ⭐ Không SELECT kiểm tra trùng tên trước: 2 request đồng thời có thể cùng lọt qua bước kiểm tra.
        #    Để ràng buộc UNIQUE của CSDL quyết định. 23505 = mã lỗi unique_violation của PostgreSQL
        if getattr(exc.orig, "pgcode", None) == "23505":
            raise HTTPException(status.HTTP_409_CONFLICT, "Đã có thư mục cùng tên ở đây") from exc
        raise


@router.get("/", response_model=list[FolderOut])
def list_folders(user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    """TOÀN BỘ thư mục của người dùng — giao diện tự dựng thanh đường dẫn và danh sách chọn khi di chuyển."""
    return db.scalars(select(Folder).where(Folder.owner_id == user_id).order_by(Folder.name, Folder.id)).all()


@router.post("/", response_model=FolderOut, status_code=status.HTTP_201_CREATED)
def create_folder(body: FolderCreate, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    if body.parent_id is not None:
        parent = get_owned_folder(db, body.parent_id, user_id)  # thư mục cha phải là của mình
        if _depth(db, parent) >= MAX_DEPTH:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Chỉ được lồng tối đa {MAX_DEPTH} cấp thư mục")
    if db.scalar(select(func.count()).select_from(Folder).where(Folder.owner_id == user_id)) >= MAX_FOLDERS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Mỗi tài khoản tối đa {MAX_FOLDERS} thư mục")
    folder = Folder(owner_id=user_id, parent_id=body.parent_id, name=body.name)
    db.add(folder)
    _commit_or_409(db)
    db.refresh(folder)
    return folder


@router.patch("/{folder_id}", response_model=FolderOut)
def rename_folder(
    folder_id: int, body: FolderRename, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)
):
    folder = get_owned_folder(db, folder_id, user_id)
    folder.name = body.name
    _commit_or_409(db)
    db.refresh(folder)
    return folder


@router.delete("/{folder_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_folder(folder_id: int, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    folder = get_owned_folder(db, folder_id, user_id)
    has_children = db.scalar(select(exists().where(Folder.parent_id == folder.id)))
    has_documents = db.scalar(select(exists().where(Document.folder_id == folder.id)))
    if has_children or has_documents:
        # ⭐ Không xóa dây chuyền: xóa cả cây = xóa hàng loạt object trong MinIO, lỗi giữa chừng rất khó gỡ
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Thư mục không trống — hãy chuyển hoặc xóa tài liệu và thư mục con trước"
        )
    db.delete(folder)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
