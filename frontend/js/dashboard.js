// Điều khiển trang chính: danh sách tài liệu, tìm kiếm, lọc, sắp xếp, thư mục, tải lên, chia sẻ, thùng rác.
//
// Cách làm việc chung: hỏi máy chủ lấy dữ liệu, rồi dùng dữ liệu đó vẽ lại trang.

// Chưa đăng nhập thì về trang đăng nhập.
requireLogin();

// Mỗi trang 12 tài liệu, tệp tối đa 50 MB, đang ở trang 1.
const PAGE_SIZE = 12;
// Trang chủ đề xuất 10 tài liệu gần đây.
const SUGGESTED_FILES = 10;
const MAX_MB = 50;
// Mỗi lần gói zip tối đa 500 MB, vì các tệp phải nằm tạm trong bộ nhớ của trình duyệt.
const MAX_ZIP_MB = 500;
let page = 1;
// Cách viết tắt để lấy một phần tử trên trang theo id.
const $ = (id) => document.getElementById(id);

// Các nút lọc: tên gửi cho máy chủ và chữ hiện trên nút.
const TYPES = [
  ["", "Tất cả"], ["pdf", "PDF"], ["word", "Word"], ["excel", "Excel"],
  ["powerpoint", "PowerPoint"], ["image", "Ảnh"], ["other", "Khác"],
];
// Bốn mục ở thanh bên: tên gửi cho máy chủ, tiêu đề, ý nghĩa của cột ngày, và câu hiện ra khi trống.
const VIEWS = {
  "#trang-chu": { api: "home", title: "Trang chủ", date: "Ngày", empty: "Chưa có tài liệu nào, bấm chuột phải để tải tệp lên" },
  "#tai-lieu-cua-toi": { api: "mine", title: "Tài liệu của tôi", date: "Ngày tải lên", empty: "Chưa có tài liệu nào, bấm chuột phải để tải tệp lên" },
  "#duoc-chia-se": { api: "shared", title: "Được chia sẻ với tôi", date: "Ngày nhận", empty: "Chưa có tài liệu nào được chia sẻ với bạn. Có đường dẫn thì bấm Dán đường dẫn chia sẻ" },
  "#thung-rac": { api: "trash", title: "Thùng rác", date: "Ngày xóa", empty: "Thùng rác trống" },
};
// Những gì trang đang nhớ: từ khóa đang tìm, loại đang lọc và đồng hồ chờ khi gõ.
let query = "";
let typeFilter = "";
let searchTimer = null;
// Cách sắp xếp và kiểu hiển thị được cất trong trình duyệt, lần sau mở lại vẫn như cũ.
let sort = localStorage.getItem("sort") === "oldest" ? "oldest" : "newest";
let layout = localStorage.getItem("layout") === "list" ? "list" : "grid";
// Toàn bộ thư mục của người dùng.
let folders = [];
// Đang đứng ở đâu. Thông tin này đọc từ thanh địa chỉ, ví dụ #trang-chu/9/11 là từ Trang chủ mở thư mục
// số 9 rồi mở tiếp số 11, nên trail là ["9", "11"]. Thư mục được chia sẻ có chữ s đứng trước mã đường dẫn,
// ví dụ s5. Nhờ vậy nút Quay lại luôn về đúng nơi đã đi vào.
let trail = [];
// Mã thư mục của mình đang mở, null là không mở thư mục nào.
let currentFolder = null;
// Thư mục được chia sẻ đang mở, gồm mã đường dẫn và mã thư mục con. null là không mở.
let currentShare = null;

// Hiện một câu thông báo ở góc màn hình. Báo thành công tự ẩn sau 5 giây, báo lỗi để lâu hơn cho kịp đọc.
let messageTimer = null;
function show(text, ok = false) {
  $("message").textContent = text;
  $("message").className = "message " + (ok ? "ok" : "error");
  clearTimeout(messageTimer);
  messageTimer = setTimeout(() => { $("message").textContent = ""; }, ok ? 5000 : 12000);
}

// Tạo một nút bấm: chữ trên nút, việc cần làm khi bấm, và kiểu trang trí.
function button(label, onClick, className = "") {
  const b = document.createElement("button");
  b.type = "button"; b.textContent = label; b.className = className; b.onclick = onClick;
  return b;
}

// ---- Khung chung của một thẻ ----
// Mọi chữ đều đặt bằng textContent, tức là coi là chữ thường. Nếu ai đó đặt tên tệp chứa mã độc thì mã
// đó chỉ hiện ra như chữ chứ không chạy. Kiểu tấn công này tên là XSS.

// Đóng menu đang mở.
function closeMenus() {
  document.querySelectorAll(".menu").forEach((m) => {
    if (m.previousSibling) m.previousSibling.setAttribute("aria-expanded", "false");
    m.remove();
  });
}
// Bấm ra ngoài hoặc nhấn phím Esc thì menu tự đóng.
document.addEventListener("click", closeMenus);
document.addEventListener("keydown", (e) => {
  if (e.key !== "Escape") return;
  // Phím Esc đóng menu trước, không có menu nào thì bỏ chọn tài liệu.
  if (document.querySelector(".menu")) closeMenus();
  else if (selected.size && !document.querySelector("dialog[open]")) clearSelection();
});

// ---- Menu chuột phải ----
// Bấm vào chỗ trống thì hiện menu Tải tệp lên và Thư mục mới. Bấm vào một thẻ thì mở menu của thẻ đó.
document.querySelector("main").addEventListener("contextmenu", (e) => {
  // Trong ô nhập thì giữ menu của trình duyệt để còn dán chữ.
  if (e.target.closest("input")) return;
  const card = e.target.closest(".doc-card, .doc-row, .folder-card");
  if (card) {
    e.preventDefault();
    closeMenus();
    card.querySelector(".dots").click();
    return;
  }
  // Mục Được chia sẻ, Thùng rác và kết quả tìm kiếm không phải chỗ để tải tệp lên.
  if (!canUpload()) return;
  e.preventDefault();
  closeMenus();
  const menu = el("div", "menu context-menu");
  const where = currentFolder === null ? "Tài liệu của tôi" : folderById(currentFolder).name;
  menu.append(
    el("p", "menu-note", `Lưu vào: ${where}`),
    button("Tải tệp lên", () => $("file").click()),
    button("Thư mục mới", createFolder),
    el("p", "menu-note", `Tệp tối đa ${MAX_MB} MB`),
  );
  $("menu-layer").replaceChildren(menu);
  // Trang được phóng to nên phải chia lại tọa độ chuột. Gần mép màn hình thì đẩy menu vào trong.
  const zoom = Number(getComputedStyle(document.body).zoom) || 1;
  const size = menu.getBoundingClientRect();
  menu.style.left = `${Math.max(0, Math.min(e.clientX, window.innerWidth - size.width - 8)) / zoom}px`;
  menu.style.top = `${Math.max(0, Math.min(e.clientY, window.innerHeight - size.height - 8)) / zoom}px`;
});
window.addEventListener("scroll", () => $("menu-layer").replaceChildren());

// Nút ba chấm ở góc thẻ. Bấm vào thì mở menu chứa các nút được truyền vào.
function menuButton(name, items) {
  const wrap = el("div", "menu-wrap");
  const dots = button("", (e) => {
    e.stopPropagation();
    const wasOpen = dots.nextSibling !== null;
    closeMenus();
    if (wasOpen) return;
    const menu = el("div", "menu");
    menu.append(...items);
    wrap.append(menu);
    dots.setAttribute("aria-expanded", "true");
  }, "dots");
  dots.innerHTML = '<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M10 4h4v4h-4zM10 10h4v4h-4zM10 16h4v4h-4z"/></svg>';
  dots.setAttribute("aria-label", `Thao tác với ${name}`);
  dots.setAttribute("aria-expanded", "false");
  wrap.append(dots);
  return wrap;
}

const formatDay = (iso) => new Date(iso).toLocaleDateString("vi-VN");

let myName = "";
// Hiện lời chào kèm tên người dùng. auth-service đang tắt thì bỏ qua, trang vẫn dùng được.
async function loadMe() {
  try {
    const me = await api("/api/auth/me");
    myName = me.username;
    $("who").textContent = `Xin chào, ${myName}`;
  } catch (_) {
    $("who").textContent = "";
  }
}

// Hiện dung lượng đã dùng ở thanh bên trái. Dùng từ 90% trở lên thì thanh chuyển sang màu đỏ.
async function loadStorage() {
  try {
    const { used_bytes: used, quota_bytes: quota } = await api("/api/files/storage");
    const text = `Đã sử dụng ${formatSize(used)} trong tổng số ${formatSize(quota)}`;
    $("storage-bar").max = quota;
    $("storage-bar").value = used;
    $("storage-text").textContent = text;
    // Khi thanh bên thu gọn chỉ còn biểu tượng, rê chuột vào vẫn đọc được số.
    $("storage").title = text;
    $("storage").classList.toggle("full", used >= quota * 0.9);
    $("storage").hidden = false;
  } catch (_) { $("storage").hidden = true; }
}

// ---- Tìm kiếm, lọc, sắp xếp ----
// Cộng số tài liệu của mọi loại.
const countAll = (byType) => Object.values(byType).reduce((sum, count) => sum + count, 0);
// Vẽ dãy nút lọc kèm số đếm, ví dụ PDF (3).
function renderChips(byType) {
  const all = countAll(byType);
  $("type-filter").replaceChildren(...TYPES.map(([key, label]) => {
    const b = button(`${label} (${key ? byType[key] : all})`, () => { typeFilter = key; page = 1; load(); },
                     "chip" + (key === typeFilter ? " active" : ""));
    b.setAttribute("aria-pressed", String(key === typeFilter));
    return b;
  }));
}

// Người dùng ngừng gõ 300 mili giây thì mới tìm. Nếu tìm theo từng phím bấm sẽ gửi quá nhiều yêu cầu
// và bị Nginx chặn. Tìm kiếm luôn quét cả tài liệu của mình lẫn tài liệu được chia sẻ, nên kết quả hiện
// ở Trang chủ dù đang đứng ở mục nào.
$("search").addEventListener("input", () => {
  clearTimeout(searchTimer);
  searchTimer = setTimeout(() => {
    // Dán nhầm đường dẫn chia sẻ vào ô tìm kiếm thì mở luôn đường dẫn đó.
    if ($("search").value.includes("/share.html#")) {
      const link = $("search").value;
      clearSearch();
      openPastedLink(link).catch((err) => show(err.message));
      return;
    }
    query = $("search").value.trim(); page = 1;
    if (query && (currentView() !== "#trang-chu" || trail.length)) window.location.hash = "#trang-chu";
    else load();
  }, 300);
});
function clearSearch() { clearTimeout(searchTimer); query = ""; $("search").value = ""; }

// Đổi cách sắp xếp.
function setSort(value) {
  sort = value; page = 1;
  localStorage.setItem("sort", sort);
  $("sort").value = sort;
  load();
}
$("sort").value = sort;
$("sort").onchange = () => setSort($("sort").value);

// Đổi giữa dạng danh sách và dạng lưới. Không phải hỏi lại máy chủ, chỉ vẽ lại dữ liệu đang có.
function setLayout(value) {
  layout = value;
  localStorage.setItem("layout", layout);
  $("layout-list").setAttribute("aria-pressed", String(layout === "list"));
  $("layout-grid").setAttribute("aria-pressed", String(layout === "grid"));
  if (lastData) renderRows(lastData.items);
}
$("layout-list").onclick = () => setLayout("list");
$("layout-grid").onclick = () => setLayout("grid");

// ---- Thư mục ----
// Tìm một thư mục theo mã số.
const folderById = (id) => folders.find((f) => f.id === id);

// Đi ngược từ một thư mục lên tới gốc để có đường dẫn đầy đủ.
function folderChain(id) {
  const chain = [];
  for (let f = folderById(id); f; f = folderById(f.parent_id)) chain.unshift(f);
  return chain;
}
function folderPath(id) { return folderChain(id).map((f) => f.name).join(" / "); }

// Tải danh sách thư mục của mình.
async function loadFolders() {
  try { folders = await api("/api/files/folders/"); }
  catch (err) { show(err.message); }
}
async function refreshFolders() { await loadFolders(); load(); }

// Đi tới một nơi bằng cách đổi địa chỉ trang, showView ở cuối tệp sẽ lo phần còn lại.
function goTo(view, steps = []) { window.location.hash = [view, ...steps].join("/"); }
// Mở tiếp một thư mục từ nơi đang đứng.
function openFolder(step) { goTo(currentView(), [...trail, step]); }

// Tên của từng thư mục trên đường đi. Thư mục được chia sẻ thì tên nằm trong câu trả lời của máy chủ.
function stepName(step, index) {
  if (currentShare) return lastData?.path[index]?.name || "";
  return folderById(Number(step)).name;
}

// Nút quay về nơi vừa đi vào: thư mục trước đó, hoặc mục ban đầu như Trang chủ.
function backButton() {
  const steps = trail.slice(0, -1);
  const b = button("", () => goTo(currentView(), steps), "btn-back");
  b.innerHTML = '<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M20 12H5M11 6l-6 6 6 6"/></svg>';
  b.append("Quay lại");
  b.title = "Về " + (steps.length ? stepName(steps.at(-1), steps.length - 1) : VIEWS[currentView()].title);
  return b;
}

// Vẽ thanh đường dẫn, bấm vào từng đoạn để quay lại chỗ đó. Khi tìm kiếm thì thanh này ghi từ khóa.
function renderCrumbs() {
  const nav = $("crumbs");
  const view = currentView();
  nav.replaceChildren();
  if (query) {
    nav.append(`Kết quả cho "${query}" trong tất cả tài liệu · `, button("Xóa tìm kiếm", () => { clearSearch(); page = 1; load(); }, "link"));
  } else if (trail.length) {
    nav.append(backButton(), button(VIEWS[view].title, () => goTo(view), "link"));
    trail.forEach((step, i) => nav.append(" › ", button(stepName(step, i), () => goTo(view, trail.slice(0, i + 1)), "link")));
  }
  nav.hidden = nav.childNodes.length === 0;
}

// Khung chung của thẻ thư mục: biểu tượng, tên, dòng ghi chú nhỏ và menu. Thư mục của mình màu vàng, thư
// mục được chia sẻ màu xám có hình người.
function folderCard(name, note, shared, onOpen, items) {
  const card = el("article", "folder-card");
  const open = button("", onOpen, "folder-open");
  const color = shared ? "#5f6b7a" : "#f2b632";
  const person = shared ? '<path d="M12 11.5a1.6 1.6 0 1 0 0-.01M9.4 16.5a2.6 2.2 0 0 1 5.2 0" fill="#fff" stroke="#fff" stroke-width="1"/>' : "";
  open.innerHTML = `<svg viewBox="0 0 24 24" fill="${color}" stroke="${color}" stroke-width="2.5" aria-hidden="true"><path d="M3.5 5.5h6l2 3h9v10h-17z"/>${person}</svg>`;
  const text = el("span", "folder-text");
  text.append(el("span", "doc-name", name));
  if (note) text.append(el("span", "folder-note", note));
  open.append(text);
  open.title = name;
  card.append(open);
  card.append(menuButton(name, items));
  return card;
}

// Thẻ của một thư mục người khác chia sẻ. Thư mục con bên trong chỉ tải xuống được, muốn gỡ thì gỡ cả thư mục.
function renderSharedFolder(f) {
  const download = button("Tải xuống", () => downloadFolder(`/api/files/shared/${f.share_id}/folders/${f.id}/contents`,
    (file) => `/api/files/shared/${f.share_id}/files/${file.id}/download`));
  if (currentShare) return folderCard(f.name, "", true, () => openFolder(f.id), [download]);
  return folderCard(f.name, `${f.owner_username} chia sẻ`, true, () => openFolder(`s${f.share_id}`), [
    download,
    button("Gỡ khỏi danh sách", () => {
      if (!confirm(`Gỡ thư mục "${f.name}" khỏi danh sách của bạn?`)) return;
      act(`/api/files/shared/${f.share_id}`, { method: "DELETE" }, "Đã gỡ khỏi danh sách");
    }, "danger"),
  ]);
}

// Thẻ của một thư mục của mình, menu có Tải xuống, Chia sẻ, Người được chia sẻ, Đổi tên và Xóa.
function renderFolderCard(f) {
  // Ở Trang chủ thì ghi thêm thư mục này nằm trong thư mục nào.
  const parent = currentView() === "#trang-chu" && !trail.length ? folderById(f.parent_id) : null;
  const note = parent ? `trong ${parent.name}` : "";
  const items = [
    button("Tải xuống", () => downloadFolder(`/api/files/folders/${f.id}/contents`, (file) => `/api/files/${file.id}/download`)),
    button("Chia sẻ", () => openShareDialog(f.name, `/api/files/folders/${f.id}/share`, true)),
  ];
  if (f.is_shared) {
    items.push(button("Người được chia sẻ", () => openPeopleDialog(f.name, `/api/files/folders/${f.id}`, f.parent_id)));
  }
  items.push(
    button("Đổi tên", async () => {
      const newName = prompt("Tên mới của thư mục:", f.name);
      if (!newName || newName.trim() === f.name) return;
      try {
        await api(`/api/files/folders/${f.id}`, { method: "PATCH", body: { name: newName.trim() } });
        show("Đã đổi tên thư mục", true);
        refreshFolders();
      } catch (err) { show(err.message); }
    }),
    button("Xóa", async () => {
      if (!confirm(`Xóa thư mục "${f.name}"?`)) return;
      try {
        await api(`/api/files/folders/${f.id}`, { method: "DELETE" });
        show("Đã xóa thư mục", true);
        refreshFolders();
      } catch (err) { show(err.message); }
    }, "danger"),
  );
  return folderCard(f.name, note, false, () => openFolder(f.id), items);
}

// Khi chọn Thư mục mới: hỏi tên rồi tạo trong thư mục đang mở.
async function createFolder() {
  const where = currentFolder === null ? "" : ` (trong "${folderById(currentFolder).name}")`;
  const name = prompt(`Tên thư mục mới${where}:`);
  if (!name || !name.trim()) return;
  try {
    await api("/api/files/folders/", { method: "POST", body: { name: name.trim(), parent_id: currentFolder } });
    show(`Đã tạo thư mục "${name.trim()}"`, true);
    refreshFolders();
  } catch (err) { show(err.message); }
}

// ---- Hộp thoại chuyển tài liệu sang thư mục khác ----
const dlgMove = $("dlg-move");
let movingDoc = null;

// Mở hộp thoại và liệt kê mọi thư mục để chọn.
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

// Bấm nút Di chuyển thì gửi thư mục đích lên máy chủ.
$("btn-do-move").onclick = async () => {
  const value = $("move-target").value;
  try {
    await api(`/api/files/${movingDoc.id}`, { method: "PATCH", body: { folder_id: value === "" ? null : Number(value) } });
    dlgMove.close();
    show(`Đã chuyển "${movingDoc.original_name}"`, true);
    load();
  } catch (err) { $("move-msg").textContent = err.message; $("move-msg").className = "message error"; }
};
$("btn-cancel-move").onclick = () => dlgMove.close();

// ---- Các việc làm được với một tài liệu ----
// Gọi máy chủ, xong thì báo kết quả và tải lại danh sách.
async function act(path, options, message) {
  try {
    await api(path, options);
    show(message, true);
  } catch (err) { show(err.message); }
  load();
  loadStorage();
}

// Địa chỉ xin đường dẫn tải, khác nhau tùy tài liệu của mình, được chia sẻ hay nằm trong thùng rác.
function downloadPath(doc) {
  if (currentView() === "#thung-rac") return `/api/files/trash/${doc.id}/download`;
  if (doc.kind === "own") return `/api/files/${doc.id}/download`;
  // Tài liệu nằm trong thư mục được chia sẻ thì có thêm mã của chính nó.
  return doc.id === null ? `/api/files/shared/${doc.share_id}/download` : `/api/files/shared/${doc.share_id}/files/${doc.id}/download`;
}

function downloadButton(doc) {
  const path = downloadPath(doc);
  return button("Tải xuống", async () => {
    try {
      // Trình duyệt tải thẳng từ kho MinIO, không đi qua file-service.
      window.location.href = (await api(path)).download_url;
    } catch (err) { show(err.message); load(); }
  });
}

// Menu của một tài liệu: trong thùng rác, được chia sẻ, và của mình có các nút khác nhau.
function docActions(doc) {
  const name = doc.original_name;
  if (currentView() === "#thung-rac") {
    return [
      button("Khôi phục", () => {
        // Thư mục cũ không còn thì máy chủ đã đổi về thư mục gốc.
        const where = doc.folder_id === null ? "Tài liệu của tôi" : folderPath(doc.folder_id);
        act(`/api/files/trash/${doc.id}/restore`, { method: "POST" }, `Đã khôi phục "${name}" về ${where}`);
      }),
      button("Xóa vĩnh viễn", () => {
        if (!confirm(`Xóa vĩnh viễn "${name}"?\nTài liệu sẽ mất hẳn, không khôi phục được.`)) return;
        act(`/api/files/trash/${doc.id}`, { method: "DELETE" }, "Đã xóa vĩnh viễn");
      }, "danger"),
    ];
  }
  if (doc.kind === "shared") {
    // Tài liệu thuộc một thư mục được chia sẻ thì không gỡ lẻ được, phải gỡ cả thư mục.
    if (doc.id !== null) return [downloadButton(doc)];
    return [
      downloadButton(doc),
      button("Gỡ khỏi danh sách", () => {
        if (!confirm(`Gỡ "${name}" khỏi danh sách của bạn?`)) return;
        act(`/api/files/shared/${doc.share_id}`, { method: "DELETE" }, "Đã gỡ khỏi danh sách");
      }, "danger"),
    ];
  }
  const items = [
    downloadButton(doc),
    button("Di chuyển", () => openMoveDialog(doc)),
    button("Chia sẻ", () => openShareDialog(name, `/api/files/${doc.id}/share`)),
  ];
  if (doc.is_shared) {
    items.push(button("Người được chia sẻ", () => openPeopleDialog(name, `/api/files/${doc.id}`, doc.folder_id)));
  }
  items.push(button("Xóa", () => {
    // Xóa nhầm thì khôi phục được, nên chỉ hỏi lại khi việc xóa làm người khác mất quyền tải.
    if (doc.is_shared && !confirm(`"${name}" đang được chia sẻ. Chuyển vào thùng rác thì mọi đường dẫn đã gửi sẽ hết tác dụng. Tiếp tục?`)) return;
    act(`/api/files/${doc.id}`, { method: "DELETE" }, `Đã chuyển "${name}" vào thùng rác`);
  }, "danger"));
  return items;
}

// ---- Chọn nhiều tài liệu ----
// Các tài liệu đang được chọn. Mỗi lần tải lại danh sách thì bỏ chọn hết.
const selected = new Map();
const docKey = (doc) => `${doc.kind}-${doc.id}-${doc.share_id}`;

// Ô đánh dấu của một tài liệu, holder là thẻ hoặc dòng chứa nó.
function selectBox(doc, holder) {
  const box = el("input", "select-box");
  box.type = "checkbox";
  box.checked = selected.has(docKey(doc));
  box.setAttribute("aria-label", `Chọn ${doc.original_name}`);
  holder.classList.toggle("selected", box.checked);
  box.onchange = () => {
    if (box.checked) selected.set(docKey(doc), doc);
    else selected.delete(docKey(doc));
    holder.classList.toggle("selected", box.checked);
    renderBulkBar();
  };
  return box;
}

function clearSelection() { selected.clear(); renderRows(lastData.items); renderBulkBar(); }
function selectPage() { lastData.items.forEach((doc) => selected.set(docKey(doc), doc)); renderRows(lastData.items); renderBulkBar(); }

// Làm lần lượt một việc với từng tài liệu. Tài liệu nào lỗi thì ghi lại rồi làm tiếp, cuối cùng báo chung.
async function forEachDoc(docs, request, doneText) {
  const failed = [];
  for (const doc of docs) {
    try { await request(doc); }
    catch (err) { failed.push(`${doc.original_name}: ${err.message}`); }
  }
  const done = docs.length - failed.length;
  if (failed.length) show(`${doneText} ${done}/${docs.length} tài liệu. Không làm được:\n${failed.join("\n")}`);
  else show(`${doneText} ${done} tài liệu`, true);
  load();
  loadStorage();
}

// Lấy từng tệp từ kho MinIO, gói lại thành một tệp zip rồi lưu. Mỗi tệp gồm tên, kích thước, địa chỉ xin
// đường dẫn tải và thư mục chứa nó trong gói. Trả về true khi lấy được đủ mọi tệp.
let zipping = false;
async function saveAsZip(items, folders, zipName) {
  // Gói lần lượt từng lượt một, vì mỗi lượt có thể chiếm tới 500 MB bộ nhớ.
  if (zipping) { show("Đang gói một lượt tải khác, bạn chờ xong rồi thử lại nhé."); return false; }
  const total = items.reduce((sum, item) => sum + item.size, 0);
  if (total > MAX_ZIP_MB * 1024 * 1024) {
    show(`Các tài liệu cần tải nặng ${formatSize(total)}. Mỗi lần chỉ tải được tối đa ${MAX_ZIP_MB} MB, bạn hãy chia ra tải nhiều lần.`);
    return false;
  }
  zipping = true;
  const bar = $("progress");
  const files = [];
  const failed = [];
  bar.value = 0; bar.hidden = false;
  try {
    for (const [i, item] of items.entries()) {
      show(`Đang lấy ${i + 1}/${items.length}: ${item.name}`, true);
      // Tệp lớn lấy lâu hơn 5 giây thì vẫn giữ dòng thông báo.
      clearTimeout(messageTimer);
      try {
        const { download_url } = await api(item.path);
        const res = await fetch(download_url);
        if (!res.ok) throw new Error("Kho lưu trữ không trả về tệp");
        files.push({ name: item.name, folder: item.folder, data: await res.arrayBuffer() });
      } catch (err) { failed.push(`${item.name}: ${err.message}`); }
      bar.value = Math.round(((i + 1) / items.length) * 100);
    }
    if (files.length) saveBlob(makeZip(files, folders), `${safeName(zipName)}.zip`);
  } finally { zipping = false; bar.hidden = true; }
  if (failed.length) show(`Đã tải ${files.length}/${items.length} tài liệu. Không tải được:\n${failed.join("\n")}`);
  else show(`Đã gói ${files.length} tài liệu vào tệp ${safeName(zipName)}.zip`, true);
  return failed.length === 0;
}

// Tải nhiều tài liệu đang chọn.
async function downloadMany(docs) {
  // Chỉ chọn một tài liệu thì tải thẳng tệp đó, không cần gói lại.
  if (docs.length === 1) { downloadButton(docs[0]).click(); return clearSelection(); }
  const day = new Date().toLocaleDateString("vi-VN").replaceAll("/", "-");
  const items = docs.map((doc) => ({ name: doc.original_name, size: doc.size_bytes, path: downloadPath(doc) }));
  if (await saveAsZip(items, [], `Tai-lieu-${day}`)) clearSelection();
}

// Tải cả thư mục: hỏi máy chủ xem bên trong có những gì, rồi gói lại đúng như cây thư mục.
async function downloadFolder(contentsPath, filePath) {
  let data;
  try { data = await api(contentsPath); }
  catch (err) { show(err.message); load(); return; }
  if (!data.files.length) return show(`Thư mục "${data.name}" chưa có tài liệu nào để tải.`);
  const items = data.files.map((file) => ({ name: file.original_name, size: file.size_bytes, path: filePath(file), folder: file.folder }));
  await saveAsZip(items, data.folders, data.name);
}

// Thanh thao tác ở cuối màn hình. Nút nào cũng ghi rõ sẽ tác động tới bao nhiêu tài liệu, vì ở Trang chủ có
// thể chọn lẫn tài liệu của mình và của người khác.
function renderBulkBar() {
  const docs = [...selected.values()];
  $("bulk-bar").hidden = docs.length === 0;
  if (!docs.length) { $("bulk-bar").replaceChildren(); return; }
  const items = [el("strong", "", `Đã chọn ${docs.length}`)];
  if (docs.length < lastData.items.length) items.push(button("Chọn cả trang", selectPage, "link"));
  if (currentView() === "#thung-rac") {
    items.push(
      button(`Khôi phục (${docs.length})`, () => forEachDoc(docs, (doc) => api(`/api/files/trash/${doc.id}/restore`, { method: "POST" }), "Đã khôi phục")),
      button(`Xóa vĩnh viễn (${docs.length})`, () => {
        if (!confirm(`Xóa vĩnh viễn ${docs.length} tài liệu đã chọn?\nCác tài liệu này sẽ mất hẳn, không khôi phục được.`)) return;
        forEachDoc(docs, (doc) => api(`/api/files/trash/${doc.id}`, { method: "DELETE" }), "Đã xóa vĩnh viễn");
      }, "danger"),
    );
  } else {
    const mine = docs.filter((doc) => doc.kind === "own");
    // Tài liệu nằm trong thư mục được chia sẻ thì không gỡ lẻ được.
    const received = docs.filter((doc) => doc.kind === "shared" && doc.id === null);
    items.push(button(`Tải xuống (${docs.length})`, () => downloadMany(docs)));
    if (mine.length) {
      items.push(button(`Xóa (${mine.length})`, () => {
        const sharing = mine.filter((doc) => doc.is_shared).length;
        if (sharing && !confirm(`Có ${sharing} tài liệu đang được chia sẻ. Chuyển vào thùng rác thì mọi đường dẫn đã gửi sẽ hết tác dụng. Tiếp tục?`)) return;
        forEachDoc(mine, (doc) => api(`/api/files/${doc.id}`, { method: "DELETE" }), "Đã chuyển vào thùng rác");
      }, "danger"));
    }
    if (received.length) {
      items.push(button(`Gỡ khỏi danh sách (${received.length})`, () => {
        if (!confirm(`Gỡ ${received.length} tài liệu khỏi danh sách của bạn?`)) return;
        forEachDoc(received, (doc) => api(`/api/files/shared/${doc.share_id}`, { method: "DELETE" }), "Đã gỡ khỏi danh sách");
      }, "danger"));
    }
  }
  items.push(button("Bỏ chọn", clearSelection, "link"));
  $("bulk-bar").replaceChildren(...items);
}

// ---- Vẽ danh sách tài liệu ----
// Tên tài liệu. Tên dài bị cắt bớt, rê chuột vào sẽ thấy tên đầy đủ.
function docName(doc) {
  const name = el("span", "doc-name", doc.original_name);
  name.title = doc.original_name;
  return name;
}

// Chủ sở hữu: chữ cái đầu trong ô màu, kèm chữ tôi hoặc tên người chia sẻ.
function ownerLabel(doc) {
  const mine = doc.kind === "own";
  const owner = el("span", "owner" + (mine ? " mine" : ""));
  owner.append(el("span", "initial", (mine ? myName || "tôi" : doc.owner_username)[0].toUpperCase()),
               el("span", "", mine ? "tôi" : doc.owner_username));
  owner.title = mine ? "Chủ sở hữu là bạn" : `${doc.owner_username} chia sẻ cho bạn`;
  return owner;
}

// Vị trí của tài liệu. Tài liệu của mình thì bấm vào để mở thư mục chứa nó.
function placeLabel(doc) {
  if (doc.kind === "shared") return el("span", "", "Được chia sẻ với tôi");
  const name = doc.folder_id === null ? "Tài liệu của tôi" : folderById(doc.folder_id)?.name || "Thư mục khác";
  if (currentView() === "#thung-rac") return el("span", "", name);
  if (doc.folder_id === currentFolder && currentFolder !== null) return el("span", "", name);
  const b = button(name, () => (doc.folder_id === null ? goTo("#tai-lieu-cua-toi") : openFolder(doc.folder_id)), "link");
  b.title = "Mở " + (doc.folder_id === null ? name : folderPath(doc.folder_id));
  return b;
}

// Dạng lưới: dòng đầu có biểu tượng, tên và nút ba chấm, giữa là hình xem trước, dưới là thông tin.
function renderCard(doc) {
  const card = el("article", "doc-card");
  const head = el("div", "doc-head");
  head.append(typeIcon(doc.category), docName(doc), menuButton(doc.original_name, docActions(doc)));
  const foot = el("div", "doc-foot");
  const info = el("span", "", isSuggesting() ? reason(doc) : `${formatSize(doc.size_bytes)} · ${formatDay(doc.time)}`);
  info.title = `${dateLabel(doc)}: ${formatDate(doc.time)}`;
  foot.append(info, ownerLabel(doc));
  if (doc.expires_at) foot.append(el("span", "where", "Hết hạn " + formatDate(doc.expires_at)));
  const key = doc.id === null ? `share-${doc.share_id}` : `doc-${doc.id}`;
  card.append(head, previewBox(doc, key, downloadPath(doc)), foot);
  head.prepend(selectBox(doc, card));
  return card;
}

// Đang ở Trang chủ, không mở thư mục, không tìm kiếm thì trang chỉ đề xuất vài thứ gần đây.
function isSuggesting() { return currentView() === "#trang-chu" && !trail.length && !query; }
// Vì sao tài liệu được đề xuất.
function reason(doc) {
  return `${doc.kind === "own" ? "Bạn đã tải lên" : `${doc.owner_username} đã chia sẻ`} · ${formatDay(doc.time)}`;
}
// Tiêu đề của cột ngày. Bên trong thư mục luôn là ngày tải lên.
function dateTitle() { return trail.length ? "Ngày tải lên" : VIEWS[currentView()].date; }
// Trong kết quả tìm kiếm hai loại tài liệu nằm chung nên phải nói rõ là ngày tải lên hay ngày nhận.
function dateLabel(doc) {
  if (currentView() !== "#trang-chu" || trail.length) return dateTitle();
  return doc.kind === "own" ? "Ngày tải lên" : "Ngày nhận";
}

// Dạng danh sách: mỗi tài liệu một dòng. Bấm vào tiêu đề cột ngày để đảo chiều sắp xếp.
function renderTable(items) {
  const view = currentView();
  const lastColumn = view === "#duoc-chia-se" ? "Hết hạn" : "Vị trí";
  const head = el("tr");
  const suggesting = isSuggesting();
  const dateHead = el("th", suggesting ? "col-reason" : "col-date", suggesting ? "Lý do đề xuất" : "");
  if (!suggesting) dateHead.append(button(`${dateTitle()} ${sort === "newest" ? "↓" : "↑"}`, () => setSort(sort === "newest" ? "oldest" : "newest"), "sort-head"));
  if (!suggesting) dateHead.setAttribute("aria-sort", sort === "newest" ? "descending" : "ascending");
  // Ô ở dòng tiêu đề chọn hoặc bỏ chọn cả trang.
  const all = el("input", "select-box");
  all.type = "checkbox";
  all.checked = items.every((doc) => selected.has(docKey(doc)));
  all.setAttribute("aria-label", "Chọn cả trang");
  all.onchange = () => (all.checked ? selectPage() : clearSelection());
  const allHead = el("th", "col-select");
  allHead.append(all);
  head.append(allHead, el("th", "", "Tên"), el("th", "col-owner", "Chủ sở hữu"), dateHead,
              el("th", "col-size", "Kích thước"), el("th", "col-place", lastColumn), el("th", "col-menu"));
  const body = el("tbody");
  items.forEach((doc) => {
    const row = el("tr", "doc-row");
    const cell = (className, ...content) => { const td = el("td", className); td.append(...content); row.append(td); };
    const name = el("div", "row-name");
    name.append(typeIcon(doc.category), docName(doc));
    cell("col-select", selectBox(doc, row));
    cell("", name);
    cell("col-owner", ownerLabel(doc));
    cell(suggesting ? "col-reason" : "col-date", suggesting ? reason(doc) : formatDate(doc.time));
    cell("col-size", formatSize(doc.size_bytes));
    cell("col-place", view === "#duoc-chia-se" ? formatDate(doc.expires_at) : placeLabel(doc));
    cell("col-menu", menuButton(doc.original_name, docActions(doc)));
    body.append(row);
  });
  const table = el("table", "doc-table");
  const thead = el("thead");
  thead.append(head);
  table.append(thead, body);
  return table;
}

function renderRows(items) {
  $("rows").className = layout === "grid" || items.length === 0 ? "doc-grid" : "";
  if (items.length) $("rows").replaceChildren(...(layout === "grid" ? items.map(renderCard) : [renderTable(items)]));
  else $("rows").replaceChildren(...($("folders").childElementCount ? [] : [el("p", "empty", emptyText())]));
}

// Câu hiện ra khi không có tài liệu nào.
function emptyText() {
  if (query || typeFilter) return "Không tìm thấy tài liệu nào khớp";
  return trail.length ? "Thư mục này chưa có tài liệu" : VIEWS[currentView()].empty;
}

// Hỏi máy chủ danh sách của mục đang xem rồi vẽ lại. loadCount đánh số từng lần hỏi, câu trả lời về muộn
// của mục đã rời đi thì bỏ qua.
let lastData = null;
let loadCount = 0;
async function load() {
  loadCount += 1;
  const current = loadCount;
  const view = VIEWS[currentView()];
  const suggesting = isSuggesting();
  const params = new URLSearchParams({ view: view.api, sort, page, size: PAGE_SIZE });
  // Trang chủ chỉ lấy vài tài liệu mới nhất.
  if (suggesting) { params.set("sort", "newest"); params.set("size", SUGGESTED_FILES); }
  if (query) params.set("q", query);
  if (typeFilter) params.set("type", typeFilter);
  if (currentShare) {
    params.set("view", "shared"); params.set("share", currentShare.id);
    if (currentShare.folder) params.set("folder", currentShare.folder);
  } else if (currentFolder !== null || view.api === "mine") {
    params.set("view", "mine"); params.set("folder", currentFolder === null ? "root" : currentFolder);
  }
  try {
    const data = await api(`/api/files/browse?${params}`);
    if (current !== loadCount) return;
    const pages = suggesting ? 1 : Math.max(1, Math.ceil(data.total / PAGE_SIZE));
    // Đang ở trang cuối mà vừa xóa hết thì lùi về trang trước.
    if (page > pages) { page = pages; load(); return; }
    lastData = data;
    selected.clear();
    renderBulkBar();
    const last = trail.length - 1;
    $("title").textContent = query ? "Kết quả tìm kiếm" : trail.length ? stepName(trail[last], last) : view.title;
    // Con số cạnh tiêu đề tính cả tài liệu trong thư mục con, còn data.total chỉ là số tài liệu đang liệt kê.
    const all = typeFilter ? data.total : countAll(data.by_type);
    $("total").textContent = suggesting ? "" : `(${all})`;
    // Trang chủ không có nút lọc và ô sắp xếp, thay vào đó là hai tiêu đề đề xuất.
    $("type-filter").hidden = suggesting;
    $("sort").hidden = suggesting;
    $("head-files").hidden = !suggesting;
    $("head-folders").hidden = !suggesting || data.folders.length === 0;
    $("hint").hidden = !canUpload();
    $("btn-paste-link").hidden = view.api !== "shared" || trail.length > 0;
    $("btn-empty-trash").hidden = view.api !== "trash";
    $("btn-empty-trash").disabled = data.total === 0;
    renderChips(data.by_type);
    renderCrumbs();
    $("folders").replaceChildren(...folderCards(data));
    // Thư mục chỉ hiện ở trang 1, các trang sau dành cho tệp.
    $("folders").hidden = suggesting ? isCollapsed("head-folders") : page > 1;
    $("rows").hidden = suggesting && isCollapsed("head-files");
    renderRows(data.items);
    $("pager").hidden = suggesting || data.total === 0;
    renderPager(pages, data.total, all - data.total);
  } catch (err) {
    if (current !== loadCount) return;
    show(err.message);
    // Thư mục vừa bị chủ ngừng chia sẻ thì quay ra ngoài.
    if (currentShare) goTo(currentView());
  }
}

// Vẽ thanh chuyển trang: đang xem tệp thứ mấy, rồi các nút số trang. Nhiều trang thì chỉ hiện trang đầu,
// trang cuối và vài trang quanh trang đang xem, chỗ bỏ qua thay bằng dấu ba chấm. inFolders là số tài liệu
// nằm trong các thư mục con nên không có trong danh sách này.
function renderPager(pages, total, inFolders) {
  const first = (page - 1) * PAGE_SIZE + 1;
  $("page-info").textContent = `Hiển thị ${first}–${Math.min(page * PAGE_SIZE, total)} trong ${total} tài liệu`
    + (inFolders ? `, ${inFolders} tài liệu khác nằm trong thư mục` : "");
  $("prev").disabled = page <= 1;
  $("next").disabled = page >= pages;
  const numbers = [];
  let before = 0;
  // Khoảng số trang ở giữa. Đang ở đầu thì hiện 1 đến 5, đang ở cuối thì hiện 5 trang cuối.
  const from = Math.min(page - 1, pages - 4);
  const to = Math.max(page + 1, 5);
  for (let n = 1; n <= pages; n += 1) {
    if (n !== 1 && n !== pages && (n < from || n > to)) continue;
    // Chỉ bỏ qua đúng một trang thì hiện luôn số đó, không cần dấu ba chấm.
    if (n - before === 2) numbers.push(pageButton(n - 1));
    else if (n - before > 2) numbers.push(el("span", "muted", "…"));
    numbers.push(pageButton(n));
    before = n;
  }
  $("page-numbers").replaceChildren(...numbers);
}
function pageButton(n) {
  const b = button(String(n), () => goToPage(n), n === page ? "active" : "");
  b.setAttribute("aria-label", `Trang ${n}`);
  if (n === page) b.setAttribute("aria-current", "page");
  return b;
}
// Sang trang khác thì cuộn lên đầu, để xem từ tệp đầu tiên của trang đó.
function goToPage(n) {
  if (n === page) return;
  page = n;
  load();
  window.scrollTo(0, 0);
}

// Chọn thư mục để vẽ. Thư mục của mình lấy từ danh sách đã tải sẵn vì cần đủ thông tin cho menu.
function folderCards(data) {
  // Lọc theo loại thì tài liệu trong thư mục đã được liệt kê ra hết, nên không cần hiện thư mục nữa.
  if (query || typeFilter || currentView() === "#thung-rac") return [];
  if (currentFolder !== null || (currentView() === "#tai-lieu-cua-toi" && !currentShare)) {
    return folders.filter((f) => f.parent_id === currentFolder).map(renderFolderCard);
  }
  return data.folders.map((f) => (f.kind === "shared" ? renderSharedFolder(f) : renderFolderCard(folderById(f.id) || f)));
}

// Bấm vào tiêu đề Thư mục đề xuất hoặc Tệp đề xuất để thu gọn phần đó.
function isCollapsed(id) { return $(id).getAttribute("aria-expanded") === "false"; }
[["head-folders", "folders"], ["head-files", "rows"]].forEach(([head, body]) => {
  $(head).onclick = () => {
    const collapsed = !isCollapsed(head);
    $(head).setAttribute("aria-expanded", String(!collapsed));
    $(body).hidden = collapsed;
  };
});

// ---- Chia sẻ tài liệu và thư mục ----
const dlg = $("dlg-share");
let sharingPath = null;

function shareMsg(text, ok = false) {
  $("share-msg").textContent = text;
  $("share-msg").className = "message " + (ok ? "ok" : "error");
}

// Dùng chung cho tài liệu và thư mục, chỉ khác địa chỉ gửi lên máy chủ.
function openShareDialog(name, path, isFolder = false) {
  sharingPath = path;
  $("share-title").textContent = isFolder ? "Chia sẻ thư mục" : "Chia sẻ tài liệu";
  $("share-name").textContent = name;
  $("share-note").hidden = !isFolder;
  $("share-result").hidden = true;
  // Xin máy chủ một mã chia sẻ rồi ghép thành đường dẫn. Mã đặt sau dấu # nên trình duyệt không gửi mã
  // lên máy chủ khi mở trang.
  $("btn-create-link").disabled = false;
  shareMsg("");
  dlg.showModal();
}

$("btn-create-link").onclick = async () => {
  try {
    const r = await api(sharingPath, {
      method: "POST", body: { expires_days: Number($("share-days").value) },
    });
    $("share-link").value = `${window.location.origin}/share.html#${r.token}`;
    $("share-expires").textContent = formatDate(r.expires_at);
    $("share-result").hidden = false;
    // Khóa nút để không lỡ tay tạo nhiều đường dẫn.
    $("btn-create-link").disabled = true;
    refreshFolders();
  } catch (err) { shareMsg(err.message); }
};

// Sao chép đường dẫn. Trình duyệt chặn cách mới thì dùng cách cũ.
$("btn-copy-link").onclick = async () => {
  const input = $("share-link");
  try {
    await navigator.clipboard.writeText(input.value);
  } catch (_) {
    input.select();
    document.execCommand("copy");
  }
  shareMsg("Đã sao chép đường dẫn", true);
};
$("btn-close-share").onclick = () => dlg.close();

// ---- Người được chia sẻ ----
// Hộp thoại dùng chung cho tài liệu và thư mục. managing giữ tên và địa chỉ của thứ đang xem.
let managing = null;

function peopleMsg(text, ok = false) {
  $("people-msg").textContent = text;
  $("people-msg").className = "message " + (ok ? "ok" : "error");
}

// Một dòng trong danh sách: tên tài khoản, ngày nhận và nút ngừng hoặc cho phép lại.
function personRow(person) {
  const row = el("li", person.blocked ? "stopped" : "");
  const text = el("span", "person-text");
  text.append(el("span", "person-name", person.username),
              el("span", "muted small", person.blocked ? "Đã ngừng chia sẻ" : `Nhận ngày ${formatDay(person.received_at)}`));
  const path = `${managing.path}/recipients/${person.user_id}`;
  const change = async (url, method, message) => {
    try {
      await api(url, { method });
      await loadPeople();
      peopleMsg(message, true);
    } catch (err) { peopleMsg(err.message); }
  };
  row.append(el("span", "initial", person.username[0].toUpperCase()), text, person.blocked
    ? button("Cho phép lại", () => change(`${path}/restore`, "POST", `${person.username} đã xem lại được`))
    : button("Ngừng chia sẻ", () => change(path, "DELETE", `Đã ngừng chia sẻ với ${person.username}`), "danger"));
  return row;
}

async function loadPeople() {
  const people = await api(`${managing.path}/recipients`);
  $("people-list").replaceChildren(...people.map(personRow));
  if (!people.length) $("people-list").append(el("li", "muted", "Chưa có ai mở đường dẫn chia sẻ."));
}

async function openPeopleDialog(name, path, parentId) {
  managing = { name, path };
  $("people-name").textContent = name;
  peopleMsg("");
  // Thư mục chứa nó cũng đang được chia sẻ thì người nhận thư mục vẫn xem được, nên phải nhắc chủ.
  const above = folderChain(parentId).filter((f) => f.is_shared).map((f) => `"${f.name}"`).join(", ");
  $("people-note").hidden = !above;
  $("people-note").textContent = `Mục này nằm trong thư mục ${above} cũng đang được chia sẻ. Ai nhận thư mục đó vẫn xem được, muốn ngăn thì ngừng chia sẻ ở thư mục.`;
  try {
    await loadPeople();
    $("dlg-people").showModal();
  } catch (err) { show(err.message); }
}

// Hủy mọi đường dẫn, kể cả đường dẫn đã gửi mà chưa ai mở.
$("btn-stop-all").onclick = async () => {
  if (!confirm(`Ngừng chia sẻ "${managing.name}" với mọi người?\nMọi đường dẫn đã gửi sẽ hết tác dụng, muốn chia sẻ tiếp phải tạo đường dẫn mới.`)) return;
  try {
    await api(`${managing.path}/share`, { method: "DELETE" });
    $("dlg-people").close();
    show("Đã ngừng chia sẻ với mọi người", true);
    refreshFolders();
  } catch (err) { peopleMsg(err.message); }
};
$("btn-close-people").onclick = () => $("dlg-people").close();

// ---- Dán đường dẫn người khác gửi ----
// Lấy mã chia sẻ, là phần sau dấu # của đường dẫn. Dán riêng mã cũng được.
function shareToken(text) {
  const token = text.trim().split("#").pop();
  return /^[\w-]{20,100}$/.test(token) ? token : null;
}

// Gửi mã lên máy chủ. Mã đúng thì tài liệu vào danh sách của mình, rồi mở mục Được chia sẻ với tôi.
async function openPastedLink(text) {
  const token = shareToken(text);
  if (!token) throw new Error("Đây không phải đường dẫn chia sẻ. Đường dẫn đúng có dạng …/share.html#mã-chia-sẻ");
  const item = await api("/api/files/shared/open", { method: "POST", body: { token } });
  const what = item.kind === "folder" ? "thư mục" : "tài liệu";
  if (item.is_owner) throw new Error(`Đây là đường dẫn chia sẻ ${what} của chính bạn`);
  show(`Đã thêm ${what} "${item.original_name}" do ${item.owner_username} chia sẻ`, true);
  if (window.location.hash === "#duoc-chia-se") load();
  else goTo("#duoc-chia-se");
}

$("btn-paste-link").onclick = () => {
  $("form-paste").reset();
  $("paste-msg").textContent = "";
  $("dlg-paste").showModal();
};
$("btn-cancel-paste").onclick = () => $("dlg-paste").close();
$("form-paste").addEventListener("submit", async (e) => {
  e.preventDefault();
  try {
    await openPastedLink($("paste-link").value);
    $("dlg-paste").close();
  } catch (err) { $("paste-msg").textContent = err.message; }
});

// ---- Dọn sạch thùng rác ----
$("btn-empty-trash").onclick = () => {
  if (!confirm("Xóa vĩnh viễn mọi tài liệu trong thùng rác?\nCác tài liệu này sẽ mất hẳn, không khôi phục được.")) return;
  act("/api/files/trash/", { method: "DELETE" }, "Đã dọn sạch thùng rác");
};

// ---- Tải tệp lên ----
// Chọn được nhiều tệp cùng lúc. Các tệp lần lượt tải lên từng cái một, tệp nào lỗi thì ghi lại rồi làm tiếp
// tệp sau, cuối cùng báo kết quả chung.
$("file").addEventListener("change", async () => {
  const files = [...$("file").files];
  // Xóa lựa chọn cũ để lần sau chọn lại đúng tệp đó vẫn được.
  $("file").value = "";
  if (!files.length) return;
  // Nhớ thư mục đích ngay từ đầu, để người dùng chuyển sang chỗ khác trong lúc chờ cũng không bị lưu nhầm.
  const target = currentFolder;
  const bar = $("progress");
  const failed = [];
  bar.hidden = false;
  for (const [i, file] of files.entries()) {
    bar.value = 0;
    show(files.length > 1 ? `Đang tải lên ${i + 1}/${files.length}: ${file.name}` : `Đang tải lên ${file.name}`, true);
    // Tệp lớn tải lâu hơn 5 giây thì vẫn giữ dòng thông báo.
    clearTimeout(messageTimer);
    try {
      if (file.size > MAX_MB * 1024 * 1024) throw new Error(`Tệp quá lớn, tối đa ${MAX_MB} MB`);
      await uploadWithProgress(file, (p) => { bar.value = p; }, target);
    } catch (err) { failed.push(`${file.name}: ${err.message}`); }
  }
  bar.hidden = true;
  const done = files.length - failed.length;
  if (failed.length) show(`Đã tải lên ${done}/${files.length} tệp. Không tải được:\n${failed.join("\n")}`);
  else show(files.length > 1 ? `Đã tải lên ${done} tệp` : `Đã tải lên "${files[0].name}"`, true);
  page = 1;
  load();
  loadStorage();
});

// Nút chuyển trang và nút đăng xuất.
$("prev").onclick = () => goToPage(page - 1);
$("next").onclick = () => goToPage(page + 1);
$("btn-logout").onclick = logout;

// ---- Thanh bên trái ----
// Mục đang xem nằm sau dấu # trên thanh địa chỉ, nên tải lại trang hay bấm nút lùi của trình duyệt vẫn đúng.
function currentView() {
  const view = window.location.hash.split("/")[0];
  return VIEWS[view] ? view : "#trang-chu";
}
// Chỉ tải lên và tạo thư mục được ở Trang chủ và Tài liệu của tôi, khi không tìm kiếm và không đứng trong
// thư mục của người khác.
function canUpload() { return !query && !currentShare && ["#trang-chu", "#tai-lieu-cua-toi"].includes(currentView()); }

// Chuyển sang mục khác: bỏ bộ lọc cũ, về trang 1 rồi tải danh sách của mục đó.
function showView() {
  const view = currentView();
  trail = window.location.hash.split("/").slice(1).filter((step) => /^s?\d+$/.test(step));
  currentShare = trail.length && trail[0][0] === "s"
    ? { id: trail[0].slice(1), folder: trail.length > 1 ? trail.at(-1) : null } : null;
  currentFolder = trail.length && !currentShare ? Number(trail.at(-1)) : null;
  // Địa chỉ trỏ tới thư mục không còn thì về mục bên ngoài.
  if (!currentShare && trail.some((step) => !folderById(Number(step)))) return goTo(view);
  if (view !== "#trang-chu" || trail.length) clearSearch();
  typeFilter = ""; page = 1;
  document.querySelectorAll("#views a").forEach((a) => {
    if (a.hash === view) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  load();
}
window.addEventListener("hashchange", () => { closeMenus(); window.scrollTo(0, 0); showView(); });
// Bấm vào một mục thì luôn về thư mục ngoài cùng và thoát tìm kiếm, kể cả khi đang đứng ở mục đó.
document.querySelectorAll("#views a").forEach((a) => {
  a.title = a.textContent;
  a.addEventListener("click", () => {
    clearSearch();
    if (a.hash === window.location.hash) showView();
  });
});

// Thu gọn thanh bên chỉ còn biểu tượng. Lựa chọn được nhớ cho lần sau.
function setSidebar(collapsed) {
  document.querySelector(".layout").classList.toggle("collapsed", collapsed);
  $("btn-sidebar").setAttribute("aria-expanded", String(!collapsed));
  localStorage.setItem("sidebar", collapsed ? "collapsed" : "open");
}
$("btn-sidebar").onclick = () => setSidebar(!document.querySelector(".layout").classList.contains("collapsed"));

// Chạy khi vừa mở trang. Cần có tên người dùng và danh sách thư mục trước rồi mới vẽ tài liệu.
setSidebar(localStorage.getItem("sidebar") === "collapsed");
setLayout(layout);
Promise.all([loadMe(), loadFolders()]).then(showView);
loadStorage();
