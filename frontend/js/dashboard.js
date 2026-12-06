requireLogin();

const PAGE_SIZE = 10;
const MAX_MB = 50;
let page = 1;
const $ = (id) => document.getElementById(id);

// v3.3 — Ngày 10: trạng thái tìm kiếm & lọc
const TYPES = [
  ["", "Tất cả"], ["pdf", "PDF"], ["word", "Word"], ["excel", "Excel"],
  ["powerpoint", "PowerPoint"], ["image", "Ảnh"], ["other", "Khác"],
];
const TYPE_TAG = { pdf: "PDF", word: "DOC", excel: "XLS", powerpoint: "PPT", image: "IMG", other: "FILE" };
let query = "";         // từ khóa đang tìm ("" = không tìm)
let typeFilter = "";    // "" = mọi loại
let lastStats = null;   // kết quả GET /stats gần nhất — để vẽ lại số đếm trên các nút lọc
let searchTimer = null;
// v3.3 — Ngày 11: trạng thái thư mục
let folders = [];          // TOÀN BỘ thư mục của người dùng (GET /folders/ trả về trong 1 lần)
let currentFolder = null;  // id thư mục đang mở; null = thư mục gốc

function show(text, ok = false) { $("message").textContent = text; $("message").className = "message " + (ok ? "ok" : "error"); }

// ⭐ Luôn dùng textContent cho dữ liệu người dùng nhập (tên file, tên thư mục) — KHÔNG dùng innerHTML → chống XSS
function cell(text) { const td = document.createElement("td"); td.textContent = text; return td; }

function button(label, onClick, className = "") {
  const b = document.createElement("button");
  b.type = "button"; b.textContent = label; b.className = className; b.onclick = onClick;
  return b;
}

async function loadMe() {
  try {
    const me = await api("/api/auth/me");
    $("who").textContent = `Xin chào, ${me.username}`;
  } catch (_) {
    // auth-service có thể đang tắt — dashboard VẪN dùng được vì file-service tự kiểm tra token
    $("who").textContent = "";
  }
}

// ───────── v3.3 — Tuần 3, Ngày 10: tìm kiếm + lọc theo loại ─────────
function isSearching() { return query !== "" || typeFilter !== ""; }

function renderChips() {
  const box = $("type-filter");
  box.replaceChildren();
  TYPES.forEach(([key, label]) => {
    const count = lastStats ? (key ? lastStats.by_type[key] : lastStats.total) : null;
    const b = button(count === null ? label : `${label} (${count})`, () => {
      typeFilter = key; page = 1; renderChips(); loadDocuments();
    }, "chip" + (key === typeFilter ? " active" : ""));
    b.setAttribute("aria-pressed", String(key === typeFilter));
    box.append(b);
  });
}

async function loadStats() {
  try { lastStats = await api("/api/files/stats"); }
  catch (_) { lastStats = null; }   // lỗi thống kê không được làm hỏng trang — vẫn lọc được, chỉ thiếu con số
  renderChips();
}

$("search").addEventListener("input", () => {
  clearTimeout(searchTimer);
  // ⭐ Chờ người dùng ngừng gõ 300 ms mới gọi API — gõ "bao cao" không bắn 7 request (Nginx giới hạn 20 request/giây)
  searchTimer = setTimeout(() => { query = $("search").value.trim(); page = 1; loadDocuments(); }, 300);
});

function listParams() {
  const p = new URLSearchParams({ page, size: PAGE_SIZE });
  if (query) p.set("q", query);
  if (typeFilter) p.set("type", typeFilter);
  // v3.3 — Ngày 11: đang duyệt thư mục → chỉ lấy tài liệu của thư mục đó; đang tìm → tìm trong TOÀN BỘ kho
  if (!isSearching()) p.set("folder", currentFolder === null ? "root" : currentFolder);
  return p;
}

// ───────── v3.3 — Tuần 3, Ngày 11: thư mục ─────────
const folderById = (id) => folders.find((f) => f.id === id);

function folderChain(id) {   // [thư mục ở gốc, ..., thư mục id]
  const chain = [];
  for (let f = folderById(id); f; f = folderById(f.parent_id)) chain.unshift(f);
  return chain;
}
function folderPath(id) { return folderChain(id).map((f) => f.name).join(" / "); }

async function loadFolders() {
  try { folders = await api("/api/files/folders/"); }
  catch (err) { show(err.message); }
  if (currentFolder !== null && !folderById(currentFolder)) currentFolder = null;   // thư mục đang mở vừa bị xóa
}
async function refreshFolders() { await loadFolders(); loadDocuments(); }

function openFolder(id) {
  currentFolder = id; page = 1;
  query = ""; typeFilter = ""; $("search").value = "";   // mở thư mục = thoát chế độ tìm kiếm
  renderChips();
  loadDocuments();
}

function renderCrumbs() {
  const nav = $("crumbs");
  nav.replaceChildren();
  if (isSearching()) {
    nav.append("Kết quả tìm trong toàn bộ kho tài liệu · ", button("Xóa bộ lọc", () => openFolder(currentFolder), "link"));
  } else {
    nav.append(button("Tài liệu của tôi", () => openFolder(null), "link"));
    folderChain(currentFolder).forEach((f) => nav.append(" › ", button(f.name, () => openFolder(f.id), "link")));
  }
  $("upload-target").textContent = "Tải lên vào: Tài liệu của tôi" + (currentFolder === null ? "" : " / " + folderPath(currentFolder));
}

function renderFolderRow(f) {
  const tr = document.createElement("tr");
  tr.className = "folder-row";
  const name = document.createElement("td");
  name.append(button("📁 " + f.name, () => openFolder(f.id), "link"));
  tr.append(name, cell("—"), cell(formatDate(f.created_at)));
  const actions = document.createElement("td");
  actions.className = "actions";
  actions.append(
    button("Đổi tên", async () => {
      const newName = prompt("Tên mới của thư mục:", f.name);
      if (!newName || newName.trim() === f.name) return;
      try {
        await api(`/api/files/folders/${f.id}`, { method: "PATCH", body: { name: newName.trim() } });
        show("Đã đổi tên thư mục", true);
        refreshFolders();
      } catch (err) { show(err.message); }   // 409 → "Đã có thư mục cùng tên ở đây"
    }),
    button("Xóa", async () => {
      if (!confirm(`Xóa thư mục "${f.name}"?`)) return;
      try {
        await api(`/api/files/folders/${f.id}`, { method: "DELETE" });
        show("Đã xóa thư mục", true);
        refreshFolders();
      } catch (err) { show(err.message); }   // 409 → "Thư mục không trống — …"
    }, "danger"),
  );
  tr.append(actions);
  return tr;
}

$("btn-new-folder").onclick = async () => {
  const where = currentFolder === null ? "" : ` (trong "${folderById(currentFolder).name}")`;
  const name = prompt(`Tên thư mục mới${where}:`);
  if (!name || !name.trim()) return;
  try {
    await api("/api/files/folders/", { method: "POST", body: { name: name.trim(), parent_id: currentFolder } });
    show(`Đã tạo thư mục "${name.trim()}"`, true);
    refreshFolders();
  } catch (err) { show(err.message); }
};

const dlgMove = $("dlg-move");
let movingDoc = null;

function openMoveDialog(doc) {
  movingDoc = doc;
  $("move-name").textContent = doc.original_name;
  const sel = $("move-target");
  sel.replaceChildren();
  const option = (value, label) => { const o = document.createElement("option"); o.value = value; o.textContent = label; return o; };
  sel.append(option("", "Tài liệu của tôi (thư mục gốc)"));
  folders.map((f) => [f.id, folderPath(f.id)])
    .sort((a, b) => a[1].localeCompare(b[1], "vi"))
    .forEach(([id, path]) => sel.append(option(id, "Tài liệu của tôi / " + path)));
  sel.value = doc.folder_id === null ? "" : String(doc.folder_id);
  $("move-msg").textContent = "";
  dlgMove.showModal();
}

$("btn-do-move").onclick = async () => {
  const value = $("move-target").value;
  try {
    await api(`/api/files/${movingDoc.id}`, { method: "PATCH", body: { folder_id: value === "" ? null : Number(value) } });
    dlgMove.close();
    show(`Đã chuyển "${movingDoc.original_name}"`, true);
    loadDocuments();
  } catch (err) { $("move-msg").textContent = err.message; $("move-msg").className = "message error"; }
};
$("btn-cancel-move").onclick = () => dlgMove.close();

// ───────── Danh sách tài liệu ─────────
// Tên file + nhãn loại (v3.3 — Ngày 10) + nhãn "Đang chia sẻ" (v3.2) + thư mục chứa khi đang tìm (v3.3 — Ngày 11)
function nameCell(doc) {
  const td = document.createElement("td");
  const tag = document.createElement("span");
  tag.className = `type-tag t-${doc.category}`;
  tag.textContent = TYPE_TAG[doc.category] || "FILE";
  td.append(tag, doc.original_name);   // append(chuỗi) tạo text node — an toàn như textContent
  if (doc.is_shared) {
    const b = document.createElement("span");
    b.className = "badge shared"; b.textContent = "Đang chia sẻ";
    td.append(b);
  }
  if (isSearching() && doc.folder_id !== null) {
    const where = document.createElement("div");
    where.className = "small muted"; where.textContent = "Trong: " + folderPath(doc.folder_id);
    td.append(where);
  }
  return td;
}

// v3.2: ngừng chia sẻ = vô hiệu hóa MỌI đường dẫn của tài liệu
async function stopSharing(doc) {
  if (!confirm(`Ngừng chia sẻ "${doc.original_name}"?\nMọi đường dẫn đã gửi sẽ hết tác dụng, người nhận không tải được nữa.`)) return;
  try {
    await api(`/api/files/${doc.id}/share`, { method: "DELETE" });
    show("Đã ngừng chia sẻ", true);
    loadDocuments();
  } catch (err) { show(err.message); }
}

function renderRow(doc) {
  const tr = document.createElement("tr");
  tr.append(nameCell(doc), cell(formatSize(doc.size_bytes)), cell(formatDate(doc.created_at)));
  const actions = document.createElement("td");
  actions.className = "actions";
  actions.append(
    button("Tải", async () => {
      try {
        const r = await api(`/api/files/${doc.id}/download`);
        window.location.href = r.download_url;   // trình duyệt tải THẲNG từ MinIO
      } catch (err) { show(err.message); }
    }),
    button("Di chuyển", () => openMoveDialog(doc)),   // v3.3 — Ngày 11
    button("Chia sẻ", () => openShareDialog(doc)),    // v3.2
  );
  if (doc.is_shared) actions.append(button("Ngừng chia sẻ", () => stopSharing(doc)));   // v3.2
  actions.append(
    button("Xóa", async () => {
      if (!confirm(`Xóa "${doc.original_name}"?`)) return;
      try {
        await api(`/api/files/${doc.id}`, { method: "DELETE" });
        show("Đã xóa tài liệu", true);
        loadDocuments();
        loadStats();   // v3.3 — Ngày 10: cập nhật số đếm trên nút lọc
      } catch (err) { show(err.message); }
    }, "danger"),
  );
  tr.append(actions);
  return tr;
}

function emptyText() {
  if (isSearching()) return "Không tìm thấy tài liệu nào khớp";
  return currentFolder === null ? "Chưa có tài liệu nào" : "Thư mục trống";
}

async function loadDocuments() {
  try {
    const data = await api(`/api/files/?${listParams()}`);
    const pages = Math.max(1, Math.ceil(data.total / PAGE_SIZE));
    if (page > pages) { page = pages; return loadDocuments(); }
    const tbody = $("rows");
    tbody.replaceChildren();
    // v3.3 — Ngày 11: thư mục con hiện ở đầu trang 1 (không hiện khi đang tìm kiếm)
    const subfolders = isSearching() || page > 1 ? [] : folders.filter((f) => f.parent_id === currentFolder);
    subfolders.forEach((f) => tbody.append(renderFolderRow(f)));
    if (data.items.length === 0 && subfolders.length === 0) {
      const tr = document.createElement("tr");
      const td = cell(emptyText());
      td.colSpan = 4; td.className = "muted";
      tr.append(td); tbody.append(tr);
    }
    data.items.forEach((doc) => tbody.append(renderRow(doc)));
    $("total").textContent = `(${data.total})`;
    $("page-info").textContent = `Trang ${page}/${pages}`;
    $("prev").disabled = page <= 1;
    $("next").disabled = page >= pages;
    renderCrumbs();   // v3.3 — Ngày 11
  } catch (err) { show(err.message); }
}

// ───────── v3.2 — Tuần 3, Ngày 9: chia sẻ qua đường dẫn ─────────
const dlg = $("dlg-share");
let sharingDoc = null;

function shareMsg(text, ok = false) {
  $("share-msg").textContent = text;
  $("share-msg").className = "message " + (ok ? "ok" : "error");
}

function openShareDialog(doc) {
  sharingDoc = doc;
  $("share-name").textContent = doc.original_name;
  $("share-result").hidden = true;
  $("btn-create-link").disabled = false;
  shareMsg("");
  dlg.showModal();
}

$("btn-create-link").onclick = async () => {
  try {
    const r = await api(`/api/files/${sharingDoc.id}/share`, {
      method: "POST", body: { expires_days: Number($("share-days").value) },
    });
    // ⭐ Token nằm SAU dấu # → trình duyệt người nhận không gửi phần này lên máy chủ (không lọt vào log Nginx)
    $("share-link").value = `${window.location.origin}/share.html#${r.token}`;
    $("share-expires").textContent = formatDate(r.expires_at);
    $("share-result").hidden = false;
    $("btn-create-link").disabled = true;   // tránh bấm nhiều lần sinh nhiều đường dẫn
    loadDocuments();                          // hiện nhãn "Đang chia sẻ"
  } catch (err) { shareMsg(err.message); }
};

$("btn-copy-link").onclick = async () => {
  const input = $("share-link");
  try {
    await navigator.clipboard.writeText(input.value);
  } catch (_) {
    // Mở web bằng http://<IP máy> (không phải localhost) → trình duyệt chặn clipboard API → dùng cách cũ
    input.select();
    document.execCommand("copy");
  }
  shareMsg("Đã sao chép đường dẫn", true);
};
$("btn-close-share").onclick = () => dlg.close();

function renderSharedRow(item) {
  const tr = document.createElement("tr");
  tr.append(cell(item.original_name), cell(item.owner_username),
            cell(formatSize(item.size_bytes)), cell(formatDate(item.expires_at)));
  const actions = document.createElement("td");
  actions.className = "actions";
  actions.append(
    button("Tải", async () => {
      try {
        const r = await api(`/api/files/shared/${item.share_id}/download`);
        window.location.href = r.download_url;   // tải THẲNG từ MinIO, giống tài liệu của mình
      } catch (err) { show(err.message); loadShared(); }   // vừa bị ngừng chia sẻ → làm mới danh sách
    }),
    button("Gỡ", async () => {
      if (!confirm(`Gỡ "${item.original_name}" khỏi danh sách của bạn?`)) return;
      try {
        await api(`/api/files/shared/${item.share_id}`, { method: "DELETE" });
        loadShared();
      } catch (err) { show(err.message); }
    }, "danger"),
  );
  tr.append(actions);
  return tr;
}

async function loadShared() {
  try {
    const items = await api("/api/files/shared/");
    const tbody = $("shared-rows");
    tbody.replaceChildren();
    if (items.length === 0) {
      const tr = document.createElement("tr");
      const td = cell("Chưa có tài liệu nào được chia sẻ với bạn");
      td.colSpan = 5; td.className = "muted";
      tr.append(td); tbody.append(tr);
    }
    items.forEach((item) => tbody.append(renderSharedRow(item)));
    $("shared-total").textContent = `(${items.length})`;
  } catch (err) { show(err.message); }
}

$("form-upload").addEventListener("submit", async (e) => {
  e.preventDefault();
  const file = $("file").files[0];
  if (!file) return;
  if (file.size > MAX_MB * 1024 * 1024) return show(`File quá lớn (tối đa ${MAX_MB} MB)`);
  const bar = $("progress");
  bar.hidden = false; bar.value = 0;
  try {
    await uploadWithProgress(file, (p) => { bar.value = p; }, currentFolder);   // v3.3 — Ngày 11: vào thư mục đang mở
    show(`Đã tải lên "${file.name}"`, true);
    $("form-upload").reset();
    page = 1;
    loadDocuments();
    loadStats();   // v3.3 — Ngày 10
  } catch (err) { show(err.message); }
  finally { setTimeout(() => { bar.hidden = true; }, 800); }
});

$("prev").onclick = () => { page -= 1; loadDocuments(); };
$("next").onclick = () => { page += 1; loadDocuments(); };
$("btn-logout").onclick = logout;

loadMe();
loadStats();                         // v3.3 — Ngày 10
loadFolders().then(loadDocuments);   // v3.3 — Ngày 11: cần danh sách thư mục trước khi vẽ bảng
loadShared();                        // v3.2
