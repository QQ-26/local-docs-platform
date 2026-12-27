# File này là gì: công thức đóng gói auth-service thành image. Docker làm lần lượt từ trên xuống,
# giống làm theo công thức nấu ăn. Công thức có hai giai đoạn: giai đoạn 1 cài thư viện, giai đoạn 2
# chỉ lấy kết quả sang nên image cuối cùng gọn hơn.

# ==== Giai đoạn 1: cài thư viện ====
# Bắt đầu từ image Python 3.11 bản rút gọn.
FROM python:3.11-slim AS builder
WORKDIR /build
# Chép danh sách thư viện trước, chép mã nguồn sau. Khi chỉ sửa mã, Docker dùng lại kết quả cài thư
# viện của lần trước nên đóng gói rất nhanh.
COPY requirements.txt .
# Cài vào thư mục riêng /install để giai đoạn 2 chỉ việc bê sang.
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# ==== Giai đoạn 2: image chạy thật ====
FROM python:3.11-slim
# Không tạo tệp tạm .pyc, và in nhật ký ra ngay thay vì gom lại.
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Tạo một người dùng thường tên appuser, không có quyền quản trị và không đăng nhập được. Kẻ xấu chiếm
# được ứng dụng thì cũng không có toàn quyền.
RUN groupadd --system --gid 1000 app \
 && useradd --system --uid 1000 --gid app --no-create-home --shell /usr/sbin/nologin appuser

# Từ đây mọi lệnh chạy trong thư mục /app.
WORKDIR /app
# Lấy thư viện đã cài ở giai đoạn 1, sau đó chép mã nguồn và giao cho appuser làm chủ.
COPY --from=builder /install /usr/local
COPY --chown=appuser:app . .

# Từ dòng này trở đi chương trình chạy bằng người dùng thường.
USER appuser
# Ghi chú rằng chương trình nghe ở cổng 8001.
EXPOSE 8001

# Cách Docker kiểm tra sức khỏe: gọi thử /health/live, nhận mã 200 là khỏe.
HEALTHCHECK --interval=10s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8001/health/live', timeout=3).status == 200 else 1)"

# Lệnh chạy khi container khởi động: mở ứng dụng app nằm trong tệp app/main.py. Tắt nhật ký có sẵn của
# uvicorn vì ứng dụng đã tự ghi nhật ký dạng JSON.
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001", "--no-access-log"]
