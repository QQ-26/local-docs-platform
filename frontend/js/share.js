// v3.2 — Tuần 3, Ngày 9: trang mở từ đường dẫn chia sẻ  /share.html#<token>
requireLogin();   // chưa đăng nhập → nhớ trang này (kèm #token) → đăng nhập xong tự quay lại đây

const $ = (id) => document.getElementById(id);
function show(text, ok = false) { $("message").textContent = text; $("message").className = "message " + (ok ? "ok" : "error"); }

async function openLink() {
  const token = window.location.hash.slice(1);
  if (!token) {
    return show("Không tìm thấy mã chia sẻ trong đường dẫn. Nếu bạn đã mở tài liệu này trước đó, " +
                "hãy xem ở mục \"Được chia sẻ với tôi\" trên trang chính.");
  }
  try {
    // Gửi token trong THÂN request POST — không đưa lên URL để không bị ghi vào log
    const doc = await api("/api/files/shared/open", { method: "POST", body: { token } });
    history.replaceState(null, "", "/share.html");   // xóa token khỏi thanh địa chỉ (giống trang xác nhận email)
    $("f-name").textContent = doc.original_name;      // textContent — chống XSS
    $("f-size").textContent = formatSize(doc.size_bytes);
    $("f-owner").textContent = doc.owner_username;
    $("f-expires").textContent = formatDate(doc.expires_at);
    $("info").hidden = false;
    if (doc.is_owner) {
      $("btn-download").hidden = true;
      return show("Đây là đường dẫn chia sẻ tài liệu của chính bạn.", true);
    }
    show("Tài liệu đã được thêm vào mục \"Được chia sẻ với tôi\" trên trang chính.", true);
    $("btn-download").onclick = async () => {
      try {
        const r = await api(`/api/files/shared/${doc.share_id}/download`);
        window.location.href = r.download_url;   // tải THẲNG từ MinIO
      } catch (err) { show(err.message); }
    };
  } catch (err) { show(err.message); }
}

if (getToken()) openLink();
