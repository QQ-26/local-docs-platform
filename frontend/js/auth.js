// Điều khiển trang đăng nhập và đăng ký (index.html).

// Đã đăng nhập rồi thì vào thẳng trang chính.
if (getToken()) window.location.href = takeReturnPage();

// Lấy các phần tử trên trang để điều khiển. id ở đây trùng với id trong index.html.
const msg = document.getElementById("message");
const formLogin = document.getElementById("form-login");
const formRegister = document.getElementById("form-register");
const formResend = document.getElementById("form-resend");
const tabLogin = document.getElementById("tab-login");
const tabRegister = document.getElementById("tab-register");

// Hiện một câu thông báo, màu xanh nếu thành công, màu đỏ nếu lỗi.
function show(text, ok = false) { msg.textContent = text; msg.className = "message " + (ok ? "ok" : "error"); }

// Chuyển qua lại giữa hai thẻ Đăng nhập và Đăng ký.
function switchTab(toLogin) {
  formLogin.hidden = !toLogin;
  formRegister.hidden = toLogin;
  formResend.hidden = true;
  tabLogin.classList.toggle("active", toLogin);
  tabRegister.classList.toggle("active", !toLogin);
  show("");
}
tabLogin.onclick = () => switchTab(true);
tabRegister.onclick = () => switchTab(false);

// Hiện ô gửi lại email xác nhận.
function showResend(email = "") {
  formResend.hidden = false;
  if (email) formResend.email.value = email;
}

// Khi bấm nút Đăng nhập. preventDefault để trang không tải lại theo thói quen cũ của trình duyệt.
formLogin.addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = new FormData(formLogin);
  try {
    const data = await api("/api/auth/login", {
      method: "POST", auth: false,
      body: { username: f.get("username"), password: f.get("password") },
    });
    // Đúng mật khẩu thì cất vé rồi vào trang chính, hoặc quay lại trang đang mở dở.
    setToken(data.access_token);
    window.location.href = takeReturnPage();
  } catch (err) {
    show(err.message);
    // Mật khẩu đúng nhưng email chưa xác nhận thì hiện ô gửi lại thư.
    if (err.status === 403) showResend();
  }
});

// Nút con mắt ở ô mật khẩu đăng ký. Đổi loại ô từ password sang text thì trình duyệt hiện chữ ra.
const regPassword = document.getElementById("reg-password");
const regToggle = document.getElementById("reg-password-toggle");
function showRegPassword(visible) {
  regPassword.type = visible ? "text" : "password";
  regToggle.classList.toggle("on", visible);
  regToggle.title = visible ? "Ẩn mật khẩu" : "Hiện mật khẩu";
  regToggle.setAttribute("aria-label", regToggle.title);
}
regToggle.onclick = () => showRegPassword(regPassword.type === "password");

// Khi bấm nút Tạo tài khoản. Thành công thì chuyển về thẻ đăng nhập và điền sẵn tên.
formRegister.addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = new FormData(formRegister);
  try {
    await api("/api/auth/register", {
      method: "POST", auth: false,
      body: { username: f.get("username"), email: f.get("email"), password: f.get("password") },
    });
    const username = f.get("username");
    const email = f.get("email");
    formRegister.reset();
    showRegPassword(false);
    switchTab(true);
    formLogin.username.value = username;
    show(`Tạo tài khoản thành công! Chúng tôi đã gửi link xác nhận tới ${email}. ` +
         "Hãy mở email và bấm link, sau đó quay lại đây để đăng nhập.", true);
    showResend(email);
  } catch (err) { show(err.message); }
});

// Khi bấm nút Gửi lại email xác nhận.
formResend.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const data = await api("/api/auth/resend-verification", {
      method: "POST", auth: false, body: { email: formResend.email.value },
    });
    show(data.detail, true);
  } catch (err) { show(err.message); }
});
