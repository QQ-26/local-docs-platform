"""Phần chuẩn bị mà Alembic chạy trước mỗi lần tạo hoặc nâng cấp bảng.

Alembic so sánh các lớp trong app/models.py với bảng đang có trong cơ sở dữ liệu, rồi tìm ra
phần còn thiếu. Tệp này chỉ cho nó biết cơ sở dữ liệu ở đâu và chỉ được đụng vào ngăn nào.
"""

import os
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

# Phải import models thì Alembic mới biết có những bảng nào, dù bên dưới không dùng tới tên này. Ghi
# chú noqa để Ruff không báo dòng thừa.
from app import models  # noqa: F401
from app.database import Base

# Ngăn chứa bảng của dịch vụ này. Bên auth-service ghi là auth.
SCHEMA = "files"

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# Lấy địa chỉ cơ sở dữ liệu từ biến môi trường DATABASE_URL.
config.set_main_option("sqlalchemy.url", os.environ["DATABASE_URL"])
# Danh sách các bảng mong muốn, lấy từ models.
target_metadata = Base.metadata


def include_name(name, type_, parent_names):
    """Chỉ xem xét ngăn của dịch vụ này, bỏ qua các ngăn khác."""
    if type_ == "schema":
        return name == SCHEMA
    return True


# Chế độ offline: chỉ in ra câu lệnh SQL, không kết nối cơ sở dữ liệu.
def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        include_schemas=True,
        include_name=include_name,
        # Bảng ghi nhớ phiên bản hiện tại cũng nằm trong ngăn riêng của dịch vụ.
        version_table_schema=SCHEMA,
    )
    with context.begin_transaction():
        context.run_migrations()


# Chế độ online: kết nối thật rồi tạo bảng. Đây là chế độ được dùng khi cài đặt.
def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
        # Khi chạy Alembic, đặt ngăn mặc định là public để tên bảng luôn kèm tên ngăn, ví dụ
        # auth.users. Thiếu dòng này Alembic so sánh nhầm và đòi tạo lại những bảng đã có. Ứng dụng
        # khi chạy thật không bị ảnh hưởng.
        connect_args={"options": "-c search_path=public"},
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


# Chọn chế độ rồi chạy.
if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
