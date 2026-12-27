"""Kết nối tới PostgreSQL.

Dùng SQLAlchemy, thư viện cho phép làm việc với bảng dữ liệu bằng lớp và đối tượng Python.
"""

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings

# Đầu mối kết nối. Nó giữ sẵn một nhóm kết nối để dùng lại, vì mở kết nối mới mỗi lần rất tốn thời
# gian.
engine = create_engine(
    settings.database_url,
    # Hỏi thử kết nối còn sống không trước khi dùng. Nhờ vậy cơ sở dữ liệu vừa khởi động lại thì ứng
    # dụng tự nối lại được.
    pool_pre_ping=True,
    # Giữ sẵn 5 kết nối, lúc đông được mở thêm tối đa 5.
    pool_size=5,
    max_overflow=5,
    # Cơ sở dữ liệu hỏng thì báo lỗi sau 3 giây, không để người dùng chờ mãi.
    connect_args={"connect_timeout": 3},
)
# Khuôn tạo phiên làm việc. Một phiên giống một lần mở sổ: đọc, ghi, chốt lại rồi đóng.
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


# Lớp gốc, mọi bảng trong models.py đều kế thừa lớp này.
class Base(DeclarativeBase):
    pass


def get_db():
    """Mở một phiên làm việc cho mỗi yêu cầu, xử lý xong thì luôn đóng lại, kể cả khi có lỗi."""
    db = SessionLocal()
    try:
        # yield là đưa phiên cho nơi cần dùng rồi chờ, dùng xong mới chạy tiếp phần finally.
        yield db
    finally:
        db.close()
