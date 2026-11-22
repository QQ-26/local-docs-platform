"""Alembic env — lấy DATABASE_URL từ biến môi trường, chỉ quản lý schema của service này."""
import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

from app import models  # noqa: F401  — import để các model đăng ký vào Base.metadata
from app.database import Base

SCHEMA = "auth"  # ⚠️ file-service đổi thành "files"

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Không ghi cứng mật khẩu trong alembic.ini
config.set_main_option("sqlalchemy.url", os.environ["DATABASE_URL"])
target_metadata = Base.metadata


def include_name(name, type_, parent_names):
    """Chỉ so sánh schema của service này.

    KHÔNG đưa None (schema mặc định) vào: search_path của role chính là SCHEMA, nên None và SCHEMA
    là cùng một schema → Alembic sẽ đọc 2 lần và tưởng bảng alembic_version là bảng "thừa" cần xóa.
    """
    if type_ == "schema":
        return name == SCHEMA
    return True


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        include_schemas=True,
        include_name=include_name,
        version_table_schema=SCHEMA,  # bảng alembic_version nằm trong schema riêng
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            include_schemas=True,
            include_name=include_name,
            version_table_schema=SCHEMA,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()