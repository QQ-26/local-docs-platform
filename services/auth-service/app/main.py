# Import lớp FastAPI từ thư viện fastapi (framework để xây dựng API web bằng Python)
from fastapi import FastAPI
# Tạo ứng dụng web; title="auth-service" là tên hiển thị trên trang tài liệu tự động (/docs)
# Biến "app" này chính là thứ uvicorn nạp qua "app.main:app" trong Dockerfile
app = FastAPI(title="auth-service")

# Decorator: đăng ký hàm bên dưới xử lý request HTTP GET tới đường dẫn /health/live
@app.get("/health/live")
# Định nghĩa hàm xử lý; tên hàm "live" tùy đặt
def live():
    # Trả về dict Python, FastAPI tự chuyển thành JSON: {"status": "alive", "service": "auth-service"}
    # Endpoint "health check" dùng để kiểm tra service còn sống hay không
    return {"status": "alive", "service": "auth-service"}
