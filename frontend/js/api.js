// Phần gọi máy chủ dùng chung cho mọi trang. Các trang khác chỉ cần gọi api("/dia/chi") mà không phải
// lo gắn vé hay dịch mã lỗi.
//
// localStorage là ngăn nhớ nhỏ của trình duyệt, đóng trình duyệt vẫn còn. Ở đây dùng để cất vé đăng
// nhập.

// Tên hai ô nhớ: ô cất vé, và ô nhớ trang cần quay lại sau khi đăng nhập.
const TOKEN_KEY = "token";
const RETURN_KEY = "after_login";
// Đổi mã lỗi của máy chủ thành câu tiếng Việt cho người dùng đọc.
const ERROR_MESSAGES = {
  400: "Yêu cầu không hợp lệ",
  401: "Phiên đăng nhập đã hết hạn, vui lòng đăng nhập lại",
  403: "Bạn chưa có quyền thực hiện thao tác này",
  404: "Không tìm thấy dữ liệu",
  409: "Tên đăng nhập hoặc email đã tồn tại",
  413: "File quá lớn (tối đa 50 MB)",
  415: "Định dạng file không được hỗ trợ",
  422: "Dữ liệu nhập chưa hợp lệ",
  429: "Thao tác quá nhanh, vui lòng thử lại sau giây lát",
  502: "Dịch vụ phía sau đang gặp sự cố",
  503: "Dịch vụ đang tạm thời không sẵn sàng",
};

// Lấy vé, cất vé, và đăng xuất. Đăng xuất chỉ đơn giản là vứt vé rồi về trang đăng nhập.
function getToken() { return localStorage.getItem(TOKEN_KEY); }
function setToken(t) { localStorage.setItem(TOKEN_KEY, t); }
function logout() { localStorage.removeItem(TOKEN_KEY); window.location.href = "/index.html"; }
// Nhớ trang đang mở để đăng nhập xong quay lại đúng chỗ, ví dụ khi mở đường dẫn chia sẻ. Cất trong
// trình duyệt chứ không ghi lên địa chỉ web, để mã chia sẻ không bị gửi lên máy chủ.
function rememberPage() { localStorage.setItem(RETURN_KEY, window.location.pathname + window.location.hash); }
// Trang nào cần đăng nhập thì gọi hàm này đầu tiên. Chưa có vé là bị đưa về trang đăng nhập.
function requireLogin() { if (!getToken()) { rememberPage(); window.location.href = "/index.html"; } }
function takeReturnPage() {
  const p = localStorage.getItem(RETURN_KEY);
  localStorage.removeItem(RETURN_KEY);
  // Chỉ nhận địa chỉ trong chính trang web này, để kẻ xấu không lừa chuyển sang trang lạ.
  return p && p.startsWith("/") && !p.startsWith("//") ? p : "/dashboard.html";
}

// Máy chủ có câu giải thích riêng thì dùng luôn, không có thì dùng câu mẫu ở trên.
function errorMessage(status, detail) {
  if (typeof detail === "string") return detail;
  return ERROR_MESSAGES[status] || `Lỗi không xác định (mã ${status})`;
}

// Gửi yêu cầu tới máy chủ. await nghĩa là chờ máy chủ trả lời rồi mới làm tiếp.
async function api(path, { method = "GET", body, auth = true } = {}) {
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  // Gắn vé vào phần đầu của yêu cầu.
  if (auth && getToken()) headers["Authorization"] = `Bearer ${getToken()}`;
  const res = await fetch(path, { method, headers, body: body !== undefined ? JSON.stringify(body) : undefined });
  // Vé hết hạn thì tự đăng xuất. Mã 204 nghĩa là thành công và không có nội dung.
  if (res.status === 401 && auth) { rememberPage(); logout(); throw new Error(ERROR_MESSAGES[401]); }
  if (res.status === 204) return null;
  let data = null;
  // Trang lỗi của Nginx không phải JSON nên phải phòng trường hợp đọc không được.
  try { data = await res.json(); } catch (_) {  }
  if (!res.ok) {
    const err = new Error(errorMessage(res.status, data && data.detail));
    // Kèm mã lỗi để trang đăng nhập nhận ra mã 403, tức là email chưa xác nhận.
    err.status = res.status;
    throw err;
  }
  return data;
}

// Tải tệp lên và báo phần trăm. Dùng XMLHttpRequest vì cách gọi mới hơn là fetch không báo được tiến
// độ tải lên. folderId là thư mục đang mở, null là thư mục gốc.
function uploadWithProgress(file, onProgress, folderId = null) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/files/upload");
    xhr.setRequestHeader("Authorization", `Bearer ${getToken()}`);
    xhr.upload.onprogress = (e) => { if (e.lengthComputable) onProgress(Math.round((e.loaded / e.total) * 100)); };
    xhr.onload = () => {
      let data = null;
      try { data = JSON.parse(xhr.responseText); } catch (_) {  }
      if (xhr.status === 401) { logout(); return reject(new Error(ERROR_MESSAGES[401])); }
      if (xhr.status >= 200 && xhr.status < 300) resolve(data);
      else reject(new Error(errorMessage(xhr.status, data && data.detail)));
    };
    xhr.onerror = () => reject(new Error("Không kết nối được tới máy chủ"));
    // Đóng gói tệp và mã thư mục rồi gửi đi.
    const form = new FormData();
    form.append("file", file);
    if (folderId !== null) form.append("folder_id", folderId);
    xhr.send(form);
  });
}

// Đổi số byte thành KB, MB hoặc GB cho dễ đọc, viết số kiểu Việt Nam như 464,7 MB.
function formatSize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  const units = ["KB", "MB", "GB"];
  let value = bytes / 1024;
  let i = 0;
  while (value >= 1024 && i < units.length - 1) { value /= 1024; i += 1; }
  return `${value.toLocaleString("vi-VN", { maximumFractionDigits: 1 })} ${units[i]}`;
}
// Đổi ngày giờ sang kiểu Việt Nam.
function formatDate(iso) { return new Date(iso).toLocaleString("vi-VN"); }
