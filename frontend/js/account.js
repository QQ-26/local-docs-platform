// Tuần 3 – Ngày 8 — dùng chung cho 3 trang: verify-email.html · forgot-password.html · reset-password.html
// Trang nào chạy phần nào được xác định bằng thuộc tính <body data-page="...">
const msg = document.getElementById("message");
function show(text, ok = false) { msg.textContent = text; msg.className = "message " + (ok ? "ok" : "error"); }

// Lấy token từ link (…?token=xxx) rồi XÓA khỏi thanh địa chỉ: token không nằm lại trong lịch sử trình duyệt
function takeTokenFromUrl() {
  const token = new URLSearchParams(window.location.search).get("token");
  if (token) history.replaceState(null, "", window.location.pathname);
  return token;
}

const page = document.body.dataset.page;

// ── Trang xác nhận email: tự gửi POST ngay khi mở trang ──
// (Link trong email trỏ tới TRANG WEB chứ không trỏ thẳng API GET: máy quét link của hộp thư sẽ không tiêu mất token)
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

// ── Trang quên mật khẩu ──
if (page === "forgot") {
  const form = document.getElementById("form-forgot");
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const data = await api("/api/auth/forgot-password", {
        method: "POST", auth: false, body: { email: form.email.value },
      });
      show(data.detail, true);   // luôn cùng một câu — không tiết lộ email có tồn tại hay không
      form.reset();
    } catch (err) { show(err.message); }
  });
}

// ── Trang đặt mật khẩu mới ──
if (page === "reset") {
  const form = document.getElementById("form-reset");
  const token = takeTokenFromUrl();
  if (!token) {
    show("Link đặt lại mật khẩu thiếu mã. Hãy mở lại đúng link trong email.");
    form.querySelector("button").disabled = true;
  }
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    if (form.password.value !== form.confirm.value) return show("Hai mật khẩu không khớp");
    try {
      const data = await api("/api/auth/reset-password", {
        method: "POST", auth: false, body: { token, new_password: form.password.value },
      });
      show(`${data.detail} Đang chuyển về trang đăng nhập…`, true);
      form.querySelector("button").disabled = true;
      setTimeout(() => { window.location.href = "/index.html"; }, 2500);
    } catch (err) { show(err.message); }
  });
}
