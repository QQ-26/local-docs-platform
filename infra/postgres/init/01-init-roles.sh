#!/bin/bash
# Postgres tự chạy file này MỘT LẦN khi volume pgdata còn rỗng.
# Mục đích: cưỡng chế ranh giới dữ liệu giữa 2 microservice ngay ở TẦNG CSDL.
set -e

psql -v ON_ERROR_STOP=1 --username "$POSTGRES_USER" --dbname "$POSTGRES_DB" <<EOSQL
-- 1. Hai tài khoản đăng nhập riêng cho 2 service
CREATE ROLE auth_user  LOGIN PASSWORD '${AUTH_DB_PASSWORD}';
CREATE ROLE files_user LOGIN PASSWORD '${FILES_DB_PASSWORD}';

-- 2. Mỗi service sở hữu đúng một schema
CREATE SCHEMA auth  AUTHORIZATION auth_user;
CREATE SCHEMA files AUTHORIZATION files_user;

-- 3. Khóa schema public: không role thường nào được dùng/tạo bảng ở đó
REVOKE ALL ON SCHEMA public FROM PUBLIC;

-- 4. Chỉ 2 role này (và superuser) được kết nối vào database
REVOKE ALL ON DATABASE ${POSTGRES_DB} FROM PUBLIC;
GRANT CONNECT ON DATABASE ${POSTGRES_DB} TO auth_user, files_user;

-- 5. Schema mặc định khi mỗi role kết nối
ALTER ROLE auth_user  SET search_path TO auth;
ALTER ROLE files_user SET search_path TO files;

-- KHÔNG cấp chéo: auth_user không có quyền gì trên schema files và ngược lại
-- → CSDL tự từ chối mọi truy vấn vượt ranh giới.
EOSQL

echo "[init-roles] Da tao role auth_user, files_user va schema auth, files"