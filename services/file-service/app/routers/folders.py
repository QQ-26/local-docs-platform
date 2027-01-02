"""Các địa chỉ API về thư mục: xem, tạo, đổi tên, xóa, liệt kê để tải xuống.

Thư mục chỉ là các dòng trong bảng folders. Mỗi tài liệu có cột folder_id cho biết nó nằm ở
đâu. Đổi tên thư mục hay chuyển tài liệu chỉ là sửa một dòng, không phải chép tệp nào trong
kho.
"""

from fastapi import APIRouter, Depends, HTTPException, Response, status
from sqlalchemy import Text, cast, exists, func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user_id
from app.models import Document, Folder, Share
from app.schemas import FolderContents, FolderCreate, FolderFile, FolderOut, FolderRename

router = APIRouter(prefix="/folders", tags=["folders"])

# Lồng tối đa 5 cấp, mỗi tài khoản tối đa 500 thư mục, để dữ liệu không phình vô hạn.
MAX_DEPTH = 5
MAX_FOLDERS = 500


# Lấy một thư mục và kiểm tra đúng chủ. Không có hay của người khác đều trả 404.
def get_owned_folder(db: Session, folder_id: int, user_id: int) -> Folder:
    folder = db.get(Folder, folder_id)
    if folder is None or folder.owner_id != user_id:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy thư mục")
    return folder


def _depth(db: Session, folder: Folder) -> int:
    """Đếm thư mục đang ở cấp thứ mấy bằng cách đi ngược lên thư mục cha cho tới gốc. Thư mục nằm ngay
    ở gốc là cấp 1. Vòng lặp chắc chắn dừng vì hệ thống không cho chuyển thư mục, nên không thể có
    chuyện A nằm trong B mà B lại nằm trong A.
    """
    depth = 1
    while folder.parent_id is not None:
        folder = db.get(Folder, folder.parent_id)
        depth += 1
    return depth


# Ghi vào cơ sở dữ liệu, trùng tên thì báo mã 409.
def _commit_or_409(db: Session) -> None:
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        # Không kiểm tra trùng tên từ trước, vì hai yêu cầu cùng lúc có thể cùng lọt qua. Để cơ sở dữ
        # liệu quyết định thì chắc chắn hơn. 23505 là mã lỗi trùng dữ liệu của PostgreSQL.
        if getattr(exc.orig, "pgcode", None) == "23505":
            raise HTTPException(status.HTTP_409_CONFLICT, "Đã có thư mục cùng tên ở đây") from exc
        raise


@router.get("/", response_model=list[FolderOut])
def list_folders(user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    """Trả về toàn bộ thư mục của người dùng, giao diện tự ghép thành cây."""
    folders = db.scalars(select(Folder).where(Folder.owner_id == user_id).order_by(Folder.name, Folder.id)).all()
    # Tìm các thư mục đang được chia sẻ, để menu có thêm nút Người được chia sẻ.
    shared_ids = set(
        db.scalars(
            select(Share.folder_id)
            .join(Folder, Folder.id == Share.folder_id)
            .where(Folder.owner_id == user_id, Share.revoked_at.is_(None), Share.expires_at > func.now())
        )
    )
    return [FolderOut.model_validate(f).model_copy(update={"is_shared": f.id in shared_ids}) for f in folders]


# ---- Liệt kê để tải cả thư mục ----
def folder_contents(db: Session, folder: Folder) -> FolderContents:
    """Mọi thư mục con và tài liệu bên trong, kèm đường đi tính từ chính thư mục này.

    Truy vấn tự gọi lại chính nó để lần xuống từng cấp, mỗi cấp nối thêm tên vào đường đi. Nối bằng dấu
    gạch chéo thì không nhầm được, vì tên thư mục không được chứa dấu này.
    """
    tree = (
        select(Folder.id.label("id"), cast(Folder.name, Text).label("path"))
        .where(Folder.id == folder.id)
        .cte("folder_tree", recursive=True)
    )
    tree = tree.union_all(
        select(Folder.id, tree.c.path + "/" + cast(Folder.name, Text)).where(Folder.parent_id == tree.c.id)
    )
    # Tài liệu trong thùng rác hoặc đang tải lên dở thì không lấy.
    files = db.execute(
        select(Document.id, Document.original_name, Document.size_bytes, tree.c.path.label("folder"))
        .join(tree, Document.folder_id == tree.c.id)
        .where(Document.status == "ready")
        .order_by(tree.c.path, Document.original_name, Document.id)
    ).all()
    return FolderContents(
        name=folder.name,
        folders=db.scalars(select(tree.c.path).order_by(tree.c.path)).all(),
        files=[FolderFile.model_validate(row) for row in files],
    )


@router.get("/{folder_id}/contents", response_model=FolderContents)
def list_folder_contents(folder_id: int, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    return folder_contents(db, get_owned_folder(db, folder_id, user_id))


# ---- Tạo thư mục ----
@router.post("/", response_model=FolderOut, status_code=status.HTTP_201_CREATED)
def create_folder(body: FolderCreate, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    # Thư mục cha phải là của mình và chưa chạm cấp thứ 5.
    if body.parent_id is not None:
        parent = get_owned_folder(db, body.parent_id, user_id)
        if _depth(db, parent) >= MAX_DEPTH:
            raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Chỉ được lồng tối đa {MAX_DEPTH} cấp thư mục")
    # Chưa vượt quá 500 thư mục.
    if db.scalar(select(func.count()).select_from(Folder).where(Folder.owner_id == user_id)) >= MAX_FOLDERS:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, f"Mỗi tài khoản tối đa {MAX_FOLDERS} thư mục")
    folder = Folder(owner_id=user_id, parent_id=body.parent_id, name=body.name)
    db.add(folder)
    _commit_or_409(db)
    db.refresh(folder)
    return folder


# ---- Đổi tên thư mục ----
@router.patch("/{folder_id}", response_model=FolderOut)
def rename_folder(
    folder_id: int, body: FolderRename, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)
):
    folder = get_owned_folder(db, folder_id, user_id)
    folder.name = body.name
    _commit_or_409(db)
    db.refresh(folder)
    return folder


# ---- Xóa thư mục ----
@router.delete("/{folder_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_folder(folder_id: int, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    folder = get_owned_folder(db, folder_id, user_id)
    # Chỉ cho xóa thư mục trống. Xóa cả cây sẽ phải xóa hàng loạt tệp trong kho, hỏng giữa chừng thì
    # rất khó sửa.
    has_children = db.scalar(select(exists().where(Folder.parent_id == folder.id)))
    has_documents = db.scalar(select(exists().where(Document.folder_id == folder.id, Document.status != "trashed")))
    if has_children or has_documents:
        raise HTTPException(
            status.HTTP_409_CONFLICT, "Thư mục không trống — hãy chuyển hoặc xóa tài liệu và thư mục con trước"
        )
    # Tài liệu trong thùng rác không tính là còn trong thư mục. Gỡ chúng khỏi thư mục sắp xóa, sau này
    # khôi phục sẽ về thư mục gốc.
    db.execute(update(Document).where(Document.folder_id == folder.id).values(folder_id=None))
    db.delete(folder)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
