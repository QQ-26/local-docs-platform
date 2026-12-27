// Dùng chung cho ba trang: xác nhận email, quên mật khẩu, đặt mật khẩu mới. Mỗi trang ghi tên của nó ở
// thẻ body, ví dụ data-page="verify", và mã bên dưới xem tên đó để biết phải làm phần nào.

const msg = document.getElementById("message");
// Hiện một câu thông báo.
function show(text, ok = false) { msg.textContent = text; msg.className = "message " + (ok ? "ok" : "error"); }

// Lấy mã trong đường dẫn của email rồi xóa mã khỏi thanh địa chỉ, để mã không nằm lại trong lịch sử
// trình duyệt.
function takeTokenFromUrl() {
  const token = new URLSearchParams(window.location.search).get("token");
  if (token) history.replaceState(null, "", window.location.pathname);
  return token;
}

const page = document.body.dataset.page;

// ---- Trang xác nhận email ----
// Mở trang là tự gửi mã lên máy chủ. Đường dẫn trong thư trỏ tới trang web chứ không trỏ thẳng tới
// API, vì máy quét thư có thể mở thử đường dẫn và làm mã bị dùng mất.
if (page === "verify") {
  const token = takeTokenFromUrl();
  if (!token) {
    show("Link xác nhận thiếu mã. Hãy mở lại đúng link trong email.");
  } else {
    api("/api/auth/verify-email", { method: "POST", auth: false, body: { token } })
      .then((data) => show(data.detail, true))
      .catch((err) => show(`${err.message}. Bạn có thể xin email xác nhận mới ở trang đăng nhập.`));
  }
}

// ---- Trang quên mật khẩu ----
// Luôn hiện cùng một câu, không cho biết email có trong hệ thống hay không.
if (page === "forgot") {
  const form = document.getElementById("form-forgot");
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const data = await api("/api/auth/forgot-password", {
        method: "POST", auth: false, body: { email: form.email.value },
      });
      show(data.detail, true);
      form.reset();
    } catch (err) { show(err.message); }
  });
}

// ---- Trang đặt mật khẩu mới ----
if (page === "reset") {
  const form = document.getElementById("form-reset");
  const token = takeTokenFromUrl();
  if (!token) {
    show("Link đặt lại mật khẩu thiếu mã. Hãy mở lại đúng link trong email.");
    form.querySelector("button").disabled = true;
  }
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    // Hai ô mật khẩu phải giống nhau.
    if (form.password.value !== form.confirm.value) return show("Hai mật khẩu không khớp");
    try {
      const data = await api("/api/auth/reset-password", {
        method: "POST", auth: false, body: { token, new_password: form.password.value },
      });
      show(`${data.detail} Đang chuyển về trang đăng nhập…`, true);
      form.querySelector("button").disabled = true;
      // Chờ 2,5 giây cho người dùng đọc thông báo rồi về trang đăng nhập.
      setTimeout(() => { window.location.href = "/index.html"; }, 2500);
    } catch (err) { show(err.message); }
  });
}
