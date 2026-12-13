"""Kết nối PostgreSQL bằng SQLAlchemy 2."""

from sqlalchemy import create_engine
from sqlalchemy.orm import DeclarativeBase, sessionmaker

from app.config import settings

engine = create_engine(
    settings.database_url,
    pool_pre_ping=True,  # ⭐ "ping" kết nối cũ trước khi dùng → tự kết nối lại sau khi Postgres restart
    pool_size=5,
    max_overflow=5,
    connect_args={"connect_timeout": 3},  # DB chết thì báo lỗi sau 3 giây, không treo lâu
)
SessionLocal = sessionmaker(bind=engine, autoflush=False, expire_on_commit=False)


class Base(DeclarativeBase):
    pass


def get_db():
    """Dependency của FastAPI: mỗi request một phiên làm việc, xong thì đóng."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()
