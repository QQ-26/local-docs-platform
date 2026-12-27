// Điều khiển trang mở đường dẫn chia sẻ, dạng /share.html#ma-bi-mat

// Chưa đăng nhập thì nhớ trang này, đăng nhập xong tự quay lại.
requireLogin();

const $ = (id) => document.getElementById(id);
function show(text, ok = false) { $("message").textContent = text; $("message").className = "message " + (ok ? "ok" : "error"); }

// Lấy mã phía sau dấu # rồi hỏi máy chủ đó là tài liệu hay thư mục nào.
async function openLink() {
  const token = window.location.hash.slice(1);
  if (!token) {
    return show("Không tìm thấy mã chia sẻ trong đường dẫn. Nếu bạn đã mở tài liệu này trước đó, " +
                "hãy xem ở mục \"Được chia sẻ với tôi\" trên trang chính.");
  }
  try {
    // Gửi mã trong thân yêu cầu, không đặt trên địa chỉ web để khỏi bị ghi vào nhật ký.
    const doc = await api("/api/files/shared/open", { method: "POST", body: { token } });
    // Xóa mã khỏi thanh địa chỉ rồi hiện thông tin tài liệu.
    history.replaceState(null, "", "/share.html");
    $("f-name").textContent = doc.original_name;
    $("f-size").textContent = formatSize(doc.size_bytes);
    $("f-owner").textContent = doc.owner_username;
    $("f-expires").textContent = formatDate(doc.expires_at);
    $("info").hidden = false;
    const isFolder = doc.kind === "folder";
    if (isFolder) {
      $("heading").textContent = "Thư mục được chia sẻ";
      $("label-name").textContent = "Tên thư mục";
      $("row-size").hidden = true;
      $("btn-download").textContent = "Mở thư mục";
    }
    const what = isFolder ? "thư mục" : "tài liệu";
    // Chủ tự mở đường dẫn của mình thì không cần nút tải.
    if (doc.is_owner) {
      $("btn-download").hidden = true;
      return show(`Đây là đường dẫn chia sẻ ${what} của chính bạn.`, true);
    }
    show(`Đã thêm ${what} vào mục "Được chia sẻ với tôi" trên trang chính.`, true);
    // Thư mục thì mở trên trang chính để xem bên trong.
    if (isFolder) {
      $("btn-download").onclick = () => { window.location.href = `/dashboard.html#duoc-chia-se/s${doc.share_id}`; };
      return;
    }
    // Bấm Tải xuống: xin đường dẫn có chữ ký rồi tải thẳng từ kho.
    $("btn-download").onclick = async () => {
      try {
        const r = await api(`/api/files/shared/${doc.share_id}/download`);
        window.location.href = r.download_url;
      } catch (err) { show(err.message); }
    };
  } catch (err) { show(err.message); }
}

if (getToken()) openLink();
