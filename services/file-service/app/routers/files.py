# Các địa chỉ API về tài liệu: tải lên, xem danh sách, tìm kiếm, tải xuống, chuyển thư mục, xóa.
#
# Cách đọc một hàm API:
# - Dòng @router.get, post, patch, delete cho biết hàm chạy khi nào: lấy, gửi, sửa hay xóa.
# - user_id do hàm soát vé trong deps.py cung cấp, người gọi không tự khai được.
# - db là phiên làm việc với cơ sở dữ liệu.
# - raise HTTPException là dừng lại và báo lỗi kèm mã số.

import hashlib
import mimetypes
import os
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

# Import cả tệp storage thay vì từng hàm, để bài kiểm thử thay được kho thật bằng kho giả.
from app import storage
from app.config import settings
from app.database import get_db
from app.deps import get_current_user_id
from app.models import Document, Share
from app.routers.folders import get_owned_folder
from app.schemas import DocumentMove, DocumentOut, DocumentPage, DocumentStats, DownloadOut, StorageOut
from app.search import CATEGORIES, Category, category_of, contains_pattern, normalize_name

router = APIRouter(tags=["files"])

# Các đuôi tệp được phép tải lên. Ngoài danh sách này đều bị từ chối, ví dụ .exe.
ALLOWED_EXTENSIONS = {
    ".pdf",
    ".doc",
    ".docx",
    ".xls",
    ".xlsx",
    ".ppt",
    ".pptx",
    ".txt",
    ".md",
    ".csv",
    ".png",
    ".jpg",
    ".jpeg",
    ".zip",
}
# Tên loại tệp đầy đủ của Word, Excel, PowerPoint, vì không phải máy nào cũng tự nhận ra.
EXTRA_TYPES = {
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".md": "text/markdown",
}
# Mỗi lần đọc 1 MB, để tệp 50 MB không chiếm 50 MB bộ nhớ.
CHUNK_SIZE = 1024 * 1024


# Lấy một tài liệu và kiểm tra đúng chủ. Không tồn tại hay là của người khác đều trả 404 như nhau, để
# kẻ xấu đổi số trên đường dẫn cũng không biết tài liệu nào có thật. Kiểu tấn công đó tên là IDOR.
def _get_owned_document(db: Session, doc_id: int, user_id: int) -> Document:
    doc = db.get(Document, doc_id)
    if doc is None or doc.owner_id != user_id or doc.status != "ready":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy tài liệu")
    return doc


# Trong các tài liệu đã cho, tìm xem cái nào đang được chia sẻ, để menu có thêm nút Người được chia sẻ.
def find_shared_ids(db: Session, doc_ids: list[int]) -> set[int]:
    if not doc_ids:
        return set()
    return set(
        db.scalars(
            select(Share.document_id).where(
                Share.document_id.in_(doc_ids), Share.revoked_at.is_(None), Share.expires_at > func.now()
            )
        )
    )


# Cộng dung lượng mọi tệp của một người. Tệp trong thùng rác vẫn nằm trong kho nên vẫn được tính.
def used_bytes(db: Session, user_id: int) -> int:
    return int(db.scalar(select(func.coalesce(func.sum(Document.size_bytes), 0)).where(Document.owner_id == user_id)))


# ---- Tải tệp lên ----
@router.post("/upload", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
def upload_document(
    file: UploadFile = File(...),
    # Thư mục đích. Bỏ trống là thư mục gốc.
    folder_id: int | None = Form(None),
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    # Kiểm tra thư mục đích là của chính mình, làm trước khi đọc tệp cho đỡ tốn công.
    if folder_id is not None:
        get_owned_folder(db, folder_id, user_id)

    # Bước 1. Lấy tên tệp, bỏ phần đường dẫn nếu có, rồi xem đuôi có được phép không.
    original_name = os.path.basename((file.filename or "").replace("\\", "/")).strip()
    ext = os.path.splitext(original_name)[1].lower()
    if not original_name or ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Định dạng file không được hỗ trợ")

    # Bước 2. Đọc từng khối 1 MB. Vừa đọc vừa cộng dung lượng và tính dấu vân tay SHA-256. Vượt 50 MB
    # thì dừng ngay với mã 413.
    max_bytes = settings.max_upload_mb * 1024 * 1024
    sha256 = hashlib.sha256()
    size = 0
    while chunk := file.file.read(CHUNK_SIZE):
        size += len(chunk)
        if size > max_bytes:
            raise HTTPException(status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, f"File vượt quá {settings.max_upload_mb} MB")
        sha256.update(chunk)
    if size == 0:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "File rỗng")
    # Quay lại đầu tệp vì vừa đọc hết, lát nữa còn phải gửi đi.
    file.file.seek(0)

    # Bước 3. Kiểm tra bộ nhớ của người này còn đủ chỗ không. Dòng khóa bắt hai lần tải lên cùng lúc của
    # cùng một người phải lần lượt đi qua bước này, nếu không cả hai đều thấy còn chỗ rồi cùng vượt mức.
    # Khóa tự mở khi ghi xong ở bước 5.
    db.execute(select(func.pg_advisory_xact_lock(user_id)))
    if used_bytes(db, user_id) + size > settings.storage_quota_mb * 1024 * 1024:
        raise HTTPException(
            status.HTTP_413_REQUEST_ENTITY_TOO_LARGE, "Bộ nhớ không đủ chỗ, hãy xóa vĩnh viễn bớt tài liệu"
        )

    # Bước 4. Đặt tên mới cho tệp trong kho, gồm mã người dùng và một chuỗi ngẫu nhiên. Không dùng tên
    # người dùng đặt, để tránh trùng tên và tránh tên chứa đường dẫn độc hại.
    object_key = f"u{user_id}/{uuid.uuid4().hex}{ext}"
    content_type = EXTRA_TYPES.get(ext) or mimetypes.guess_type(original_name)[0] or "application/octet-stream"

    # Bước 5. Ghi thông tin vào cơ sở dữ liệu trước với trạng thái uploading. Tài liệu ở trạng thái
    # này chưa hiện ra cho người dùng.
    doc = Document(
        owner_id=user_id,
        original_name=original_name[:255],
        object_key=object_key,
        size_bytes=size,
        content_type=content_type,
        checksum_sha256=sha256.hexdigest(),
        status="uploading",
        name_search=normalize_name(original_name[:255]),
        category=category_of(ext),
        folder_id=folder_id,
    )
    db.add(doc)
    db.commit()

    try:
        # Bước 6. Đưa tệp lên kho. Kho lỗi thì xóa dòng vừa ghi, để không còn tài liệu có tên mà không
        # có nội dung.
        storage.upload_stream(file.file, object_key, content_type)
    except Exception as exc:
        db.delete(doc)
        db.commit()
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Không lưu được file vào kho lưu trữ") from exc

    # Bước 7. Mọi thứ xong thì đổi sang ready, lúc này tài liệu mới hiện trong danh sách.
    doc.status = "ready"
    db.commit()
    db.refresh(doc)
    return doc


# ---- Xem danh sách, kèm tìm kiếm và lọc ----
@router.get("/", response_model=DocumentPage)
def list_documents(
    # page là trang thứ mấy, size là số tài liệu mỗi trang, tối đa 100.
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    # q là từ khóa tìm theo tên.
    q: str | None = Query(None, max_length=100),
    # Lọc theo nhóm loại tệp. Trên đường dẫn tham số này tên là type.
    category: Category | None = Query(None, alias="type"),
    # Chỉ xem một thư mục. Chữ root là thư mục gốc, con số là mã thư mục, bỏ trống là xem toàn bộ kho.
    folder: str | None = Query(None, pattern=r"^(root|\d+)$"),
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    # Điều kiện luôn có: tài liệu của chính mình và đã sẵn sàng. Các phần dưới chỉ thêm điều kiện khi
    # người dùng có yêu cầu.
    conditions = [Document.owner_id == user_id, Document.status == "ready"]
    if q and q.strip():
        conditions.append(Document.name_search.like(contains_pattern(q), escape="\\"))
    if category:
        conditions.append(Document.category == category)
    if folder == "root":
        conditions.append(Document.folder_id.is_(None))
    elif folder is not None:
        target = get_owned_folder(db, int(folder), user_id)
        conditions.append(Document.folder_id == target.id)

    # Đếm tổng số tài liệu khớp điều kiện, để biết có bao nhiêu trang.
    total = db.scalar(select(func.count()).select_from(Document).where(*conditions))
    # Lấy đúng một trang, mới nhất xếp trước. offset là bỏ qua các trang trước, limit là lấy bao nhiêu
    # dòng.
    rows = db.scalars(
        select(Document)
        .where(*conditions)
        .order_by(Document.created_at.desc(), Document.id.desc())
        .offset((page - 1) * size)
        .limit(size)
    ).all()
    shared_ids = find_shared_ids(db, [r.id for r in rows])
    # Ghép thông tin lại rồi trả về.
    items = [DocumentOut.model_validate(r).model_copy(update={"is_shared": r.id in shared_ids}) for r in rows]
    return DocumentPage(items=items, total=total, page=page, size=size)


# ---- Đếm tài liệu theo từng loại ----
@router.get("/stats", response_model=DocumentStats)
def document_stats(user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    rows = db.execute(
        select(Document.category, func.count())
        .where(Document.owner_id == user_id, Document.status == "ready")
        .group_by(Document.category)
    ).all()
    # Bắt đầu với đủ 6 nhóm bằng 0, sau đó điền số đếm được.
    by_type = {name: 0 for name in CATEGORIES}
    for name, count in rows:
        by_type[name] = count
    return DocumentStats(total=sum(by_type.values()), by_type=by_type)


# ---- Bộ nhớ đã dùng ----
@router.get("/storage", response_model=StorageOut)
def storage_usage(user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    return StorageOut(used_bytes=used_bytes(db, user_id), quota_bytes=settings.storage_quota_mb * 1024 * 1024)


# ---- Tải xuống ----
# Dịch vụ không gửi nội dung tệp, chỉ kiểm tra quyền rồi đưa một đường dẫn có chữ ký. Trình duyệt dùng
# đường dẫn đó để tải thẳng từ kho.
@router.get("/{doc_id}/download", response_model=DownloadOut)
def get_download_url(doc_id: int, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    doc = _get_owned_document(db, doc_id, user_id)
    url = storage.presigned_download_url(doc.object_key, doc.original_name)
    return DownloadOut(download_url=url, expires_in=settings.minio_url_expire_seconds)


# ---- Chuyển tài liệu sang thư mục khác ----
@router.patch("/{doc_id}", response_model=DocumentOut)
def move_document(
    doc_id: int, body: DocumentMove, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)
):
    doc = _get_owned_document(db, doc_id, user_id)
    if body.folder_id is not None:
        get_owned_folder(db, body.folder_id, user_id)
    # Chỉ sửa một ô trong bảng, tệp trong kho không bị động tới.
    doc.folder_id = body.folder_id
    db.commit()
    db.refresh(doc)
    return doc


# ---- Xóa tài liệu, tức là chuyển vào thùng rác ----
@router.delete("/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(doc_id: int, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    doc = _get_owned_document(db, doc_id, user_id)
    # Chỉ đổi trạng thái, tệp trong kho vẫn giữ nguyên để còn khôi phục. Xóa thật nằm ở trash.py.
    doc.status = "trashed"
    doc.deleted_at = func.now()
    # Hủy luôn các đường dẫn chia sẻ, để lúc khôi phục tài liệu không tự chia sẻ lại.
    db.execute(
        update(Share).where(Share.document_id == doc.id, Share.revoked_at.is_(None)).values(revoked_at=func.now())
    )
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
