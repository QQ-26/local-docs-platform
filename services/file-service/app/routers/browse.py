# Địa chỉ API mà trang chính dùng để lấy danh sách tài liệu.
#
# Bốn mục ở thanh bên trái đều gọi vào đây: Trang chủ, Tài liệu của tôi, Được chia sẻ với tôi, Thùng
# rác. Nhờ vậy mục nào cũng tìm, lọc, sắp xếp và chia trang giống nhau.
#
# Trang chủ gộp tài liệu của mình, tài liệu người khác chia sẻ và tài liệu trong thư mục được chia sẻ.
# Việc gộp làm ngay trong cơ sở dữ liệu bằng UNION ALL, tức là nối các danh sách thành một rồi mới sắp
# xếp và chia trang.

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import BigInteger, DateTime, String, cast, func, literal, null, select, union_all
from sqlalchemy.orm import Session

from app.database import get_db
from app.deps import get_current_user_id
from app.models import Document, Folder, Share, ShareRecipient
from app.routers.files import find_shared_ids
from app.routers.folder_shares import check_folder_access, shared_folder_tree
from app.routers.folders import get_owned_folder
from app.routers.shares import LINK_INVALID, _active, link_active, received_by
from app.schemas import BrowseFolder, BrowseItem, BrowsePage, FolderStep
from app.search import CATEGORIES, Category, contains_pattern

router = APIRouter(tags=["browse"])

# Trang chủ đề xuất tối đa bấy nhiêu thư mục.
SUGGESTED_FOLDERS = 5


# Các nguồn phải có các cột giống hệt nhau thì mới nối được. Cột nào nguồn đó không có thì để trống.
def _own_documents(user_id: int, state: str, time_column):
    return select(
        literal("own").label("kind"),
        Document.id.label("id"),
        cast(null(), BigInteger).label("share_id"),
        Document.original_name,
        Document.name_search,
        Document.size_bytes,
        Document.content_type,
        Document.category,
        Document.folder_id,
        cast(null(), String).label("owner_username"),
        cast(null(), DateTime(timezone=True)).label("expires_at"),
        time_column.label("time"),
    ).where(Document.owner_id == user_id, Document.status == state)


def _shared_documents(user_id: int):
    return (
        select(
            literal("shared").label("kind"),
            cast(null(), BigInteger).label("id"),
            Share.id.label("share_id"),
            Document.original_name,
            Document.name_search,
            Document.size_bytes,
            Document.content_type,
            Document.category,
            # Thư mục là của riêng chủ tài liệu, người nhận không được biết.
            cast(null(), BigInteger).label("folder_id"),
            Share.owner_username,
            Share.expires_at,
            ShareRecipient.received_at.label("time"),
        )
        .join(ShareRecipient, ShareRecipient.share_id == Share.id)
        .join(Document, Document.id == Share.document_id)
        .where(*received_by(user_id), *_active())
    )


# Tài liệu nằm trong các thư mục được chia sẻ, kể cả thư mục con. conditions là điều kiện thêm.
def _in_shared_folders(user_id: int, time_column, *conditions):
    tree = shared_folder_tree(user_id)
    return (
        select(
            literal("shared").label("kind"),
            Document.id.label("id"),
            Share.id.label("share_id"),
            Document.original_name,
            Document.name_search,
            Document.size_bytes,
            Document.content_type,
            Document.category,
            cast(null(), BigInteger).label("folder_id"),
            Share.owner_username,
            Share.expires_at,
            time_column.label("time"),
        )
        .select_from(tree)
        .join(Share, Share.id == tree.c.share_id)
        .join(ShareRecipient, (ShareRecipient.share_id == Share.id) & (ShareRecipient.recipient_id == user_id))
        .join(Document, Document.folder_id == tree.c.folder_id)
        .where(Document.status == "ready", *conditions)
    )


def _folder_and_below(folder_id: int):
    """Mã của một thư mục và của mọi thư mục nằm bên trong nó, ở mọi cấp."""
    tree = select(Folder.id.label("id")).where(Folder.id == folder_id).cte("folder_and_below", recursive=True)
    tree = tree.union_all(select(Folder.id).where(Folder.parent_id == tree.c.id))
    return select(tree.c.id)


def _received(user_id: int) -> list:
    """Mọi tài liệu người khác chia sẻ, gồm tài liệu chia sẻ riêng và tài liệu trong thư mục được chia sẻ."""
    # Tài liệu đã được chia sẻ riêng thì không lấy lại từ thư mục. Một tài liệu nằm trong nhiều đường dẫn
    # thư mục thì chỉ giữ một, là đường dẫn có hạn dài nhất.
    directly_shared = (
        select(Share.document_id)
        .join(ShareRecipient, ShareRecipient.share_id == Share.id)
        .where(*received_by(user_id), Share.document_id.is_not(None), *link_active())
    )
    newest = func.greatest(ShareRecipient.received_at, Document.created_at)
    inside = (
        _in_shared_folders(user_id, newest, Document.id.not_in(directly_shared))
        .distinct(Document.id)
        .order_by(Document.id, Share.expires_at.desc())
        .subquery()
    )
    return [_shared_documents(user_id), select(inside)]


def _everything(user_id: int):
    """Mọi tài liệu người này xem được, dùng cho Trang chủ và tìm kiếm."""
    return union_all(_own_documents(user_id, "ready", Document.created_at), *_received(user_id))


def _shared_folders(db: Session, user_id: int) -> list:
    """Các thư mục được chia sẻ trực tiếp, kèm lúc nhận."""
    return db.execute(
        select(Share, Folder, ShareRecipient.received_at)
        .join(ShareRecipient, ShareRecipient.share_id == Share.id)
        .join(Folder, Folder.id == Share.folder_id)
        .where(*received_by(user_id), *link_active())
        .order_by(ShareRecipient.received_at.desc(), Share.id.desc())
    ).all()


def _shared_folder_out(share: Share, folder: Folder) -> BrowseFolder:
    return BrowseFolder(
        kind="shared",
        id=folder.id,
        share_id=share.id,
        name=folder.name,
        owner_username=share.owner_username,
        expires_at=share.expires_at,
    )


def _suggested_folders(db: Session, user_id: int) -> list[BrowseFolder]:
    """Các thư mục có hoạt động gần đây nhất: vừa tạo, vừa có tài liệu mới, hoặc vừa được chia sẻ."""
    latest = func.greatest(Folder.created_at, func.max(Document.created_at))
    own = db.execute(
        select(Folder, latest)
        .outerjoin(Document, (Document.folder_id == Folder.id) & (Document.status == "ready"))
        .where(Folder.owner_id == user_id)
        .group_by(Folder.id)
        .order_by(latest.desc(), Folder.id.desc())
        .limit(SUGGESTED_FOLDERS)
    ).all()
    found = [(time, BrowseFolder(kind="own", id=folder.id, name=folder.name)) for folder, time in own]
    found += [(time, _shared_folder_out(share, folder)) for share, folder, time in _shared_folders(db, user_id)]
    found.sort(key=lambda pair: pair[0], reverse=True)
    return [folder for _, folder in found[:SUGGESTED_FOLDERS]]


def _open_shared_folder(db: Session, share_id: int, folder_id: int | None, user_id: int):
    """Mở một thư mục được chia sẻ. Trả về thư mục, các thư mục con và đường đi tới nó."""
    share = db.get(Share, share_id)
    if share is None or share.folder_id is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, LINK_INVALID)
    folder_id = folder_id or share.folder_id
    check_folder_access(db, share.id, folder_id, user_id)
    children = db.scalars(select(Folder).where(Folder.parent_id == folder_id).order_by(Folder.name)).all()
    # Đi ngược lên, dừng lại ở thư mục được chia sẻ để không lộ tên các thư mục phía trên nó.
    path = [db.get(Folder, folder_id)]
    while path[0].id != share.folder_id:
        path.insert(0, db.get(Folder, path[0].parent_id))
    steps = [FolderStep(id=f.id, name=f.name) for f in path]
    return folder_id, [_shared_folder_out(share, child) for child in children], steps


def _name_matches(rows, q: str | None) -> list:
    """Điều kiện tên chứa từ khóa. Không có từ khóa thì không có điều kiện nào."""
    return [rows.c.name_search.like(contains_pattern(q), escape="\\")] if q and q.strip() else []


@router.get("/browse", response_model=BrowsePage)
def browse(
    # Mục đang xem: home là Trang chủ, mine là Tài liệu của tôi, shared là Được chia sẻ, trash là Thùng rác.
    view: Literal["home", "mine", "shared", "trash"] = "home",
    q: str | None = Query(None, max_length=100),
    category: Category | None = Query(None, alias="type"),
    # Dùng cho mục mine, hoặc mục shared khi có share. Chữ root là thư mục gốc, con số là mã thư mục.
    folder: str | None = Query(None, pattern=r"^(root|\d+)$"),
    # Mã đường dẫn chia sẻ, để mở một thư mục được chia sẻ.
    share: int | None = None,
    sort: Literal["newest", "oldest"] = "newest",
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    # Bước 1. Chọn nguồn dữ liệu. Mốc thời gian của từng mục là ngày tải lên, ngày nhận hoặc ngày xóa.
    # whole là mọi tài liệu của nơi đang xem, kể cả trong thư mục con, dùng để đếm. here là những tài liệu
    # nằm ngay ở cấp đang đứng, để trống nghĩa là giống whole.
    folders, path, here = [], [], None
    if view == "trash":
        whole = _own_documents(user_id, "trashed", Document.deleted_at)
    elif view == "shared" and share is not None:
        subfolder = int(folder) if folder and folder != "root" else None
        target, folders, path = _open_shared_folder(db, share, subfolder, user_id)
        below = Document.folder_id.in_(_folder_and_below(target))
        whole = _in_shared_folders(user_id, Document.created_at, Share.id == share, below)
        here = _in_shared_folders(user_id, Document.created_at, Share.id == share, Document.folder_id == target)
    elif view == "shared":
        whole = union_all(*_received(user_id))
        here = _shared_documents(user_id)
        folders = [_shared_folder_out(link, item) for link, item, _ in _shared_folders(db, user_id)]
        if sort == "oldest":
            folders.reverse()
    elif view == "home":
        whole = _everything(user_id)
        if not q and page == 1:
            folders = _suggested_folders(db, user_id)
    else:
        whole = _own_documents(user_id, "ready", Document.created_at)
        if folder == "root":
            here = whole.where(Document.folder_id.is_(None))
        elif folder is not None:
            target = get_owned_folder(db, int(folder), user_id).id
            here = whole.where(Document.folder_id == target)
            whole = whole.where(Document.folder_id.in_(_folder_and_below(target)))

    # Bước 2. Đếm theo từng loại, để hiện con số trên các nút lọc như PDF (3).
    rows = whole.subquery()
    matches = _name_matches(rows, q)
    counts = db.execute(select(rows.c.category, func.count()).where(*matches).group_by(rows.c.category)).all()
    by_type = {name: 0 for name in CATEGORIES} | {name: count for name, count in counts}
    total = by_type[category] if category else sum(by_type.values())

    # Bước 3. Lọc theo loại, sắp xếp theo thời gian rồi lấy đúng một trang. Hai cột mã số đứng sau để
    # các tài liệu trùng giờ luôn giữ nguyên thứ tự khi sang trang. Lọc theo loại thì lấy cả tài liệu trong
    # thư mục con cho khớp con số trên nút, không lọc thì chỉ lấy tài liệu ở cấp đang đứng.
    if category:
        matches.append(rows.c.category == category)
    elif here is not None:
        rows = here.subquery()
        matches = _name_matches(rows, q)
        total = db.scalar(select(func.count()).select_from(rows).where(*matches))
    order = [rows.c.time, rows.c.kind, rows.c.id, rows.c.share_id]
    if sort == "newest":
        order = [column.desc() for column in order]
    found = db.execute(select(rows).where(*matches).order_by(*order).offset((page - 1) * size).limit(size)).all()

    # Bước 4. Đánh dấu tài liệu của mình đang được chia sẻ, để menu có thêm nút Người được chia sẻ.
    shared_ids = find_shared_ids(db, [row.id for row in found if row.kind == "own"])
    items = [BrowseItem.model_validate(row).model_copy(update={"is_shared": row.id in shared_ids}) for row in found]
    return BrowsePage(items=items, total=total, page=page, size=size, by_type=by_type, folders=folders, path=path)
