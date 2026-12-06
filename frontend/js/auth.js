if (getToken()) window.location.href = takeReturnPage();   // đã đăng nhập → vào thẳng dashboard (hoặc trang chia sẻ đang mở dở — v3.2)

const msg = document.getElementById("message");
const formLogin = document.getElementById("form-login");
const formRegister = document.getElementById("form-register");
const formResend = document.getElementById("form-resend");
const tabLogin = document.getElementById("tab-login");
const tabRegister = document.getElementById("tab-register");

function show(text, ok = false) { msg.textContent = text; msg.className = "message " + (ok ? "ok" : "error"); }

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

// Tuần 3 – Ngày 8: hiện ô "Gửi lại email xác nhận"
function showResend(email = "") {
  formResend.hidden = false;
  if (email) formResend.email.value = email;
}

formLogin.addEventListener("submit", async (e) => {
  e.preventDefault();
  const f = new FormData(formLogin);
  try {
    const data = await api("/api/auth/login", {
      method: "POST", auth: false,
      body: { username: f.get("username"), password: f.get("password") },
    });
    setToken(data.access_token);
    window.location.href = takeReturnPage();   // v3.2: quay lại trang chia sẻ nếu đang mở dở
  } catch (err) {
    show(err.message);
    if (err.status === 403) showResend();   // đúng mật khẩu nhưng email chưa xác nhận
  }
});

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
    switchTab(true);
    formLogin.username.value = username;
    show(`Tạo tài khoản thành công! Chúng tôi đã gửi link xác nhận tới ${email}. ` +
         "Hãy mở email và bấm link, sau đó quay lại đây để đăng nhập.", true);
    showResend(email);
  } catch (err) { show(err.message); }
});

formResend.addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    const data = await api("/api/auth/resend-verification", {
      method: "POST", auth: false, body: { email: formResend.email.value },
    });
    show(data.detail, true);
  } catch (err) { show(err.message); }
});
