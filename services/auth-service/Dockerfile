# ================= Giai đoạn 1: cài thư viện =================
FROM python:3.11-slim AS builder
WORKDIR /build
COPY requirements.txt .
# --prefix=/install: cài vào thư mục riêng để giai đoạn 2 chỉ việc chép sang
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt

# ================= Giai đoạn 2: image chạy thật =================
FROM python:3.11-slim
# Không sinh file .pyc; in log ra ngay (không đệm) để docker logs thấy tức thì
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

# Tạo user KHÔNG có quyền root, không có thư mục home, không đăng nhập được
RUN groupadd --system --gid 1000 app \
 && useradd --system --uid 1000 --gid app --no-create-home --shell /usr/sbin/nologin appuser

WORKDIR /app
# Chỉ chép thư viện đã cài từ giai đoạn 1, không chép công cụ build
COPY --from=builder /install /usr/local
COPY --chown=appuser:app . .

# ⭐ Từ đây mọi lệnh (và tiến trình ứng dụng) chạy bằng appuser
USER appuser
EXPOSE 8001

# Healthcheck mặc định của image (compose có thể ghi đè)
HEALTHCHECK --interval=10s --timeout=5s --start-period=20s --retries=3 \
  CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8001/health/live', timeout=3).status == 200 else 1)"

# --no-access-log: tắt log truy cập của uvicorn vì đã có log JSON của middleware
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001", "--no-access-log"]
