#!/bin/bash
# File này là gì: script chia cơ sở dữ liệu thành hai ngăn riêng cho hai dịch vụ. PostgreSQL tự chạy
# nó đúng một lần, khi cơ sở dữ liệu còn trống.
#
# Hình dung một tủ hồ sơ có hai ngăn, mỗi ngăn một chìa. auth-service chỉ có chìa ngăn auth,
# file-service chỉ có chìa ngăn files. Mã lỗi hay bị tấn công thì cũng không mở được ngăn của bên kia.

# Gặp lỗi thì dừng ngay, không chạy tiếp.
set -e

# Mở công cụ psql bằng tài khoản quản trị rồi gửi vào các câu lệnh SQL cho tới chữ EOSQL. Trong SQL,
# dòng bắt đầu bằng hai dấu gạch là chú thích.
psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<EOSQL
-- Bước 1. Tạo hai tài khoản đăng nhập, mỗi dịch vụ một tài khoản.
CREATE ROLE auth_user  LOGIN PASSWORD '${AUTH_DB_PASSWORD}';
CREATE ROLE files_user LOGIN PASSWORD '${FILES_DB_PASSWORD}';

-- Bước 2. Tạo hai ngăn chứa bảng, gọi là schema, và giao mỗi ngăn cho đúng chủ.
CREATE SCHEMA auth  AUTHORIZATION auth_user;
CREATE SCHEMA files AUTHORIZATION files_user;

-- Bước 3. Khóa ngăn public có sẵn để không ai đặt bảng lung tung vào đó.
REVOKE ALL ON SCHEMA public FROM PUBLIC;

-- Bước 4. Chỉ hai tài khoản trên được vào cơ sở dữ liệu này.
REVOKE ALL ON DATABASE ${POSTGRES_DB} FROM PUBLIC;
GRANT CONNECT ON DATABASE ${POSTGRES_DB} TO auth_user, files_user;

-- Bước 5. Mỗi tài khoản khi vào sẽ tự mở đúng ngăn của mình.
-- Không có dòng nào cấp quyền chéo, nên đọc sang ngăn bên kia sẽ bị báo permission denied.
ALTER ROLE auth_user  SET search_path TO auth;
ALTER ROLE files_user SET search_path TO files;

EOSQL

echo "[init-roles] Da tao role auth_user, files_user va schema auth, files"
