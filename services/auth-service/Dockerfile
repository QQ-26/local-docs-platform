# Image gốc: Python 3.11 bản "slim" (gọn nhẹ, đã cài sẵn Python)
FROM python:3.11-slim
# Đặt thư mục làm việc trong container là /app (các lệnh sau chạy tại đây; chưa có thì tự tạo)
WORKDIR /app
# Copy riêng requirements.txt trước để tận dụng cache: nếu file này không đổi thì không phải cài lại thư viện
COPY requirements.txt .
# Cài các thư viện Python; --no-cache-dir không lưu cache của pip để image nhỏ hơn
RUN pip install --no-cache-dir -r requirements.txt
# Copy toàn bộ mã nguồn còn lại (thư mục hiện tại trên máy) vào /app trong container
COPY . .
# Ghi chú (tài liệu hóa) rằng ứng dụng lắng nghe ở cổng 8001; bản thân lệnh này không mở cổng
EXPOSE 8001
# Lệnh chạy khi container start: chạy uvicorn (web server), nạp biến "app" trong file app/main.py,
# lắng nghe trên mọi địa chỉ mạng (0.0.0.0, để container khác truy cập được) ở cổng 8001
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8001"]
