import hashlib
import mimetypes
import os
import uuid

from fastapi import APIRouter, Depends, File, Form, HTTPException, Query, Response, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

# ⚠️ Import CẢ MODULE storage (không "from app.storage import ...") để test thay được bằng bản giả
from app import storage
from app.config import settings
from app.database import get_db
from app.deps import get_current_user_id
from app.models import Document, Share
from app.routers.folders import get_owned_folder  # v3.3 — Ngày 11
from app.schemas import DocumentMove, DocumentOut, DocumentPage, DocumentStats, DownloadOut
from app.search import CATEGORIES, Category, category_of, contains_pattern, normalize_name  # v3.3 — Ngày 10

router = APIRouter(tags=["files"])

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
EXTRA_TYPES = {
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".md": "text/markdown",
}
CHUNK_SIZE = 1024 * 1024  # đọc từng khối 1 MB — không nạp cả file vào RAM


def _get_owned_document(db: Session, doc_id: int, user_id: int) -> Document:
    doc = db.get(Document, doc_id)
    # ⭐ "Không tồn tại" và "của người khác" đều trả 404 → không tiết lộ id nào tồn tại (chống IDOR)
    if doc is None or doc.owner_id != user_id or doc.status != "ready":
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Không tìm thấy tài liệu")
    return doc


# ───────────────────────── Tuần 3 – Ngày 3: upload ─────────────────────────
@router.post("/upload", response_model=DocumentOut, status_code=status.HTTP_201_CREATED)
def upload_document(
    file: UploadFile = File(...),
    folder_id: int | None = Form(None),  # v3.3 — Ngày 11: tải thẳng vào thư mục; bỏ trống = thư mục gốc
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    # v3.3 — Ngày 11: thư mục đích phải là của chính người dùng (chống IDOR) — kiểm tra TRƯỚC khi đọc file
    if folder_id is not None:
        get_owned_folder(db, folder_id, user_id)

    # 1. Tên & đuôi file
    original_name = os.path.basename((file.filename or "").replace("\\", "/")).strip()
    ext = os.path.splitext(original_name)[1].lower()
    if not original_name or ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, "Định dạng file không được hỗ trợ")

    # 2. Đọc từng khối: đếm kích thước + tính SHA-256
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
    file.file.seek(0)

    # 3. Tên lưu trữ an toàn: KHÔNG dùng tên gốc (chống path traversal, chống trùng)
    object_key = f"u{user_id}/{uuid.uuid4().hex}{ext}"
    content_type = EXTRA_TYPES.get(ext) or mimetypes.guess_type(original_name)[0] or "application/octet-stream"

    # 4. Pha 1 — ghi bản ghi trạng thái "uploading"
    doc = Document(
        owner_id=user_id,
        original_name=original_name[:255],
        object_key=object_key,
        size_bytes=size,
        content_type=content_type,
        checksum_sha256=sha256.hexdigest(),
        status="uploading",
        name_search=normalize_name(original_name[:255]),  # v3.3 — Ngày 10
        category=category_of(ext),  # v3.3 — Ngày 10: suy từ ĐUÔI file do server kiểm tra, không tin trình duyệt
        folder_id=folder_id,  # v3.3 — Ngày 11
    )
    db.add(doc)
    db.commit()

    # 5. Pha 2 — đưa file lên MinIO; lỗi thì xóa bản ghi để không để lại "file ma"
    try:
        storage.upload_stream(file.file, object_key, content_type)
    except Exception as exc:
        db.delete(doc)
        db.commit()
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Không lưu được file vào kho lưu trữ") from exc

    # 6. Hoàn tất
    doc.status = "ready"
    db.commit()
    db.refresh(doc)
    return doc


# ───────────────────────── Tuần 3 – Ngày 2: danh sách (+ v3.3 tìm kiếm, lọc, thư mục) ─────────────────────────
@router.get("/", response_model=DocumentPage)
def list_documents(
    page: int = Query(1, ge=1),
    size: int = Query(20, ge=1, le=100),
    # v3.3 — Ngày 10: tìm theo tên (không phân biệt hoa/thường, có dấu hay không dấu)
    q: str | None = Query(None, max_length=100),
    # v3.3 — Ngày 10: lọc theo nhóm loại. Tên tham số trên URL là "type" (alias) vì "type" là hàm có sẵn của Python
    category: Category | None = Query(None, alias="type"),
    # v3.3 — Ngày 11: "root" = thư mục gốc · số = id thư mục · BỎ TRỐNG = toàn bộ kho (tìm kiếm dùng cách này)
    folder: str | None = Query(None, pattern=r"^(root|\d+)$"),
    user_id: int = Depends(get_current_user_id),
    db: Session = Depends(get_db),
):
    conditions = [Document.owner_id == user_id, Document.status == "ready"]
    # v3.3 — Ngày 10: chỉ THÊM điều kiện vào câu truy vấn — phân trang và total tự đúng theo bộ lọc
    if q and q.strip():
        conditions.append(Document.name_search.like(contains_pattern(q), escape="\\"))
    if category:
        conditions.append(Document.category == category)
    # v3.3 — Ngày 11
    if folder == "root":
        conditions.append(Document.folder_id.is_(None))
    elif folder is not None:
        target = get_owned_folder(db, int(folder), user_id)  # 404 nếu không phải thư mục của mình
        conditions.append(Document.folder_id == target.id)

    total = db.scalar(select(func.count()).select_from(Document).where(*conditions))
    rows = db.scalars(
        select(Document)
        .where(*conditions)
        .order_by(Document.created_at.desc(), Document.id.desc())
        .offset((page - 1) * size)
        .limit(size)
    ).all()
    # v3.2: đánh dấu tài liệu nào đang có đường dẫn chia sẻ còn hiệu lực (1 truy vấn cho cả trang)
    shared_ids = set()
    if rows:
        shared_ids = set(
            db.scalars(
                select(Share.document_id).where(
                    Share.document_id.in_([r.id for r in rows]),
                    Share.revoked_at.is_(None),
                    Share.expires_at > func.now(),
                )
            )
        )
    items = [DocumentOut.model_validate(r).model_copy(update={"is_shared": r.id in shared_ids}) for r in rows]
    return DocumentPage(items=items, total=total, page=page, size=size)


# ───────────────────────── v3.3 — Ngày 10: số tài liệu theo từng loại ─────────────────────────
@router.get("/stats", response_model=DocumentStats)
def document_stats(user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    rows = db.execute(
        select(Document.category, func.count())
        .where(Document.owner_id == user_id, Document.status == "ready")
        .group_by(Document.category)
    ).all()
    by_type = {name: 0 for name in CATEGORIES}  # đủ 6 nhóm, kể cả nhóm chưa có tài liệu
    for name, count in rows:
        by_type[name] = count
    return DocumentStats(total=sum(by_type.values()), by_type=by_type)


# ───────────────────────── Tuần 3 – Ngày 4: tải về ─────────────────────────
@router.get("/{doc_id}/download", response_model=DownloadOut)
def get_download_url(doc_id: int, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    doc = _get_owned_document(db, doc_id, user_id)
    url = storage.presigned_download_url(doc.object_key, doc.original_name)
    return DownloadOut(download_url=url, expires_in=settings.minio_url_expire_seconds)


# ───────────────────────── v3.3 — Ngày 11: chuyển tài liệu sang thư mục khác ─────────────────────────
@router.patch("/{doc_id}", response_model=DocumentOut)
def move_document(
    doc_id: int, body: DocumentMove, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)
):
    doc = _get_owned_document(db, doc_id, user_id)
    if body.folder_id is not None:
        get_owned_folder(db, body.folder_id, user_id)  # thư mục đích cũng phải là của mình
    doc.folder_id = body.folder_id  # ⭐ chỉ sửa 1 cột — object trong MinIO giữ nguyên tên, không phải chép
    db.commit()
    db.refresh(doc)
    return doc


# ───────────────────────── Tuần 3 – Ngày 5: xóa ─────────────────────────
@router.delete("/{doc_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(doc_id: int, user_id: int = Depends(get_current_user_id), db: Session = Depends(get_db)):
    doc = _get_owned_document(db, doc_id, user_id)
    doc.status = "deleting"
    db.commit()
    try:
        storage.delete_object(doc.object_key)
    except Exception as exc:
        doc.status = "ready"  # trả lại trạng thái để người dùng thử xóa lại
        db.commit()
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Không xóa được file trong kho lưu trữ") from exc
    db.delete(doc)
    db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
