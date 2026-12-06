// Lớp gọi API dùng chung cho mọi trang
const TOKEN_KEY = "token";
const RETURN_KEY = "after_login";   // v3.2: trang cần quay lại sau khi đăng nhập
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

function getToken() { return localStorage.getItem(TOKEN_KEY); }
function setToken(t) { localStorage.setItem(TOKEN_KEY, t); }
function logout() { localStorage.removeItem(TOKEN_KEY); window.location.href = "/index.html"; }
// v3.2: nhớ trang đang mở (vd. đường dẫn chia sẻ kèm #token) để đăng nhập xong quay lại đúng chỗ.
// Dùng localStorage (không dùng ?next=... trên URL) → token chia sẻ không bị gửi lên máy chủ.
function rememberPage() { localStorage.setItem(RETURN_KEY, window.location.pathname + window.location.hash); }
function requireLogin() { if (!getToken()) { rememberPage(); window.location.href = "/index.html"; } }
function takeReturnPage() {
  const p = localStorage.getItem(RETURN_KEY);
  localStorage.removeItem(RETURN_KEY);
  // Chỉ nhận đường dẫn NỘI BỘ ("/..." nhưng không phải "//...") → chống chuyển hướng sang trang lạ
  return p && p.startsWith("/") && !p.startsWith("//") ? p : "/dashboard.html";
}

// Server trả câu thông báo dạng chuỗi (vd. 409, 415) thì dùng luôn; còn lại dùng câu chuẩn theo mã lỗi
function errorMessage(status, detail) {
  if (typeof detail === "string") return detail;
  return ERROR_MESSAGES[status] || `Lỗi không xác định (mã ${status})`;
}

// Gọi API JSON. auth=true: tự gắn token; gặp 401 thì tự đăng xuất
async function api(path, { method = "GET", body, auth = true } = {}) {
  const headers = {};
  if (body !== undefined) headers["Content-Type"] = "application/json";
  if (auth && getToken()) headers["Authorization"] = `Bearer ${getToken()}`;
  const res = await fetch(path, { method, headers, body: body !== undefined ? JSON.stringify(body) : undefined });
  if (res.status === 401 && auth) { rememberPage(); logout(); throw new Error(ERROR_MESSAGES[401]); }
  if (res.status === 204) return null;
  let data = null;
  try { data = await res.json(); } catch (_) { /* body không phải JSON, vd. trang lỗi HTML của Nginx */ }
  if (!res.ok) {
    const err = new Error(errorMessage(res.status, data && data.detail));
    err.status = res.status;   // Tuần 3 – Ngày 8: trang đăng nhập cần biết mã 403 (email chưa xác nhận)
    throw err;
  }
  return data;
}

// Upload có thanh tiến trình — dùng XMLHttpRequest vì fetch không báo được tiến độ upload
// v3.3 — Ngày 11: folderId = thư mục đang mở (null = thư mục gốc)
function uploadWithProgress(file, onProgress, folderId = null) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open("POST", "/api/files/upload");
    xhr.setRequestHeader("Authorization", `Bearer ${getToken()}`);
    xhr.upload.onprogress = (e) => { if (e.lengthComputable) onProgress(Math.round((e.loaded / e.total) * 100)); };
    xhr.onload = () => {
      let data = null;
      try { data = JSON.parse(xhr.responseText); } catch (_) { /* bỏ qua */ }
      if (xhr.status === 401) { logout(); return reject(new Error(ERROR_MESSAGES[401])); }
      if (xhr.status >= 200 && xhr.status < 300) resolve(data);
      else reject(new Error(errorMessage(xhr.status, data && data.detail)));
    };
    xhr.onerror = () => reject(new Error("Không kết nối được tới máy chủ"));
    const form = new FormData();
    form.append("file", file);
    if (folderId !== null) form.append("folder_id", folderId);   // v3.3 — Ngày 11
    xhr.send(form);
  });
}

function formatSize(bytes) {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}
function formatDate(iso) { return new Date(iso).toLocaleString("vi-VN"); }
