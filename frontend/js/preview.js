// Vẽ hình xem trước nhỏ cho từng thẻ tài liệu.
//
// Trình duyệt tự tải tệp từ kho MinIO rồi tự đọc trang đầu, máy chủ không phải làm thêm việc gì.
// Loại tệp không đọc được thì thẻ hiện biểu tượng của loại tệp đó.

// Tệp lớn hơn 10 MB thì không xem trước, để trang không bị chậm.
const PREVIEW_MAX_BYTES = 10 * 1024 * 1024;
// Phần giải nén tối đa đọc từ một tệp Office, phòng tệp cố tình nén quá lớn làm treo trình duyệt.
const UNZIP_MAX_BYTES = 8 * 1024 * 1024;
// Hình đã vẽ được giữ lại theo mã tài liệu, chuyển thư mục rồi quay lại không phải tải lần nữa.
const previewCache = new Map();

// Tạo một phần tử kèm kiểu trang trí và chữ. Chữ luôn được coi là chữ thường, không bao giờ là mã.
function el(tag, className = "", text = "") {
  const e = document.createElement(tag);
  if (className) e.className = className;
  if (text) e.textContent = text;
  return e;
}

// ---- Biểu tượng từng loại tệp ----
// Mỗi loại một màu và một nét vẽ riêng, đều là hình vuông bo nhẹ góc.
const ICONS = {
  pdf: ["#d93025", '<path d="M7 5h7l3 3v11H7z"/><path d="M14 5v3h3"/>'],
  word: ["#1a66d6", '<path d="M6 8h12M6 12h12M6 16h7"/>'],
  excel: ["#188038", '<path d="M6 6h12v12H6zM6 12h12M12 6v12"/>'],
  powerpoint: ["#d9580d", '<path d="M5 7h14v10H5z"/><path d="M9 12h6"/>'],
  image: ["#8430ce", '<path d="M4 18l5-7 4 5 3-3 4 5z" fill="#fff"/><path d="M15 6h3v3h-3z" fill="#fff" stroke="none"/>'],
  other: ["#5f6b7a", '<path d="M7 8h10M7 12h10M7 16h10"/>'],
};
// Mục được chia sẻ không kèm loại tệp nên phải suy ra từ đuôi tên.
function categoryByName(name) {
  const ext = name.split(".").pop().toLowerCase();
  return { pdf: "pdf", doc: "word", docx: "word", xls: "excel", xlsx: "excel", csv: "excel", ppt: "powerpoint",
           pptx: "powerpoint", png: "image", jpg: "image", jpeg: "image" }[ext] || "other";
}
function typeIcon(category) {
  const [color, shape] = ICONS[category] || ICONS.other;
  const box = el("span", "type-icon");
  // Phần này chỉ ghép các nét vẽ viết sẵn ở trên, không chứa dữ liệu của người dùng.
  box.innerHTML = `<svg viewBox="0 0 24 24" fill="none" stroke="#fff" stroke-width="2" aria-hidden="true"><path d="M0 0h24v24H0z" fill="${color}" stroke="none"/>${shape}</svg>`;
  return box;
}

// ---- Đọc tệp Word, Excel, PowerPoint ----
// Ba loại này thật ra là một gói nén zip, bên trong có các tệp chữ dạng XML.

// Đọc mục lục của gói zip: tên từng tệp bên trong và vị trí của nó.
function zipEntries(buffer) {
  const view = new DataView(buffer);
  let end = buffer.byteLength - 22;
  while (end >= 0 && view.getUint32(end, true) !== 0x06054b50) end -= 1;
  if (end < 0) throw new Error("Không phải tệp zip");
  const entries = new Map();
  let pos = view.getUint32(end + 16, true);
  for (let i = view.getUint16(end + 10, true); i > 0; i -= 1) {
    const nameLength = view.getUint16(pos + 28, true);
    const name = new TextDecoder().decode(new Uint8Array(buffer, pos + 46, nameLength));
    entries.set(name, {
      method: view.getUint16(pos + 10, true), size: view.getUint32(pos + 20, true), start: view.getUint32(pos + 42, true),
    });
    pos += 46 + nameLength + view.getUint16(pos + 30, true) + view.getUint16(pos + 32, true);
  }
  return entries;
}

// Giải nén một tệp XML trong gói.
async function zipXml(buffer, entries, name) {
  const entry = entries.get(name);
  if (!entry) return null;
  const view = new DataView(buffer);
  const start = entry.start + 30 + view.getUint16(entry.start + 26, true) + view.getUint16(entry.start + 28, true);
  let stream = new Blob([new Uint8Array(buffer, start, entry.size)]).stream();
  if (entry.method === 8) stream = stream.pipeThrough(new DecompressionStream("deflate-raw"));
  const reader = stream.getReader();
  const parts = [];
  let total = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    total += value.length;
    if (total > UNZIP_MAX_BYTES) { reader.cancel(); throw new Error("Tệp quá lớn để xem trước"); }
    parts.push(value);
  }
  return new DOMParser().parseFromString(await new Blob(parts).text(), "application/xml");
}

// Lấy mọi thẻ XML theo tên, bỏ qua tiền tố như w: hay a:.
const tags = (node, name) => [...node.getElementsByTagNameNS("*", name)];
const attr = (node, name) => (node ? node.getAttribute(name) || node.getAttribute("w:" + name) || "" : "");

// Word: lấy các đoạn văn đầu tiên, giữ căn giữa và chữ đậm của tiêu đề.
async function previewWord(buffer) {
  const xml = await zipXml(buffer, zipEntries(buffer), "word/document.xml");
  const paper = el("div", "paper");
  for (const p of tags(xml, "p").slice(0, 60)) {
    const text = tags(p, "t").map((t) => t.textContent).join("").trim();
    if (!text) continue;
    const line = el("p", "", text);
    if (/^(heading|title)/i.test(attr(tags(p, "pStyle")[0], "val")) || tags(p, "b").length) line.classList.add("strong");
    if (attr(tags(p, "jc")[0], "val") === "center") line.classList.add("mid");
    paper.append(line);
    if (paper.childElementCount >= 24) break;
  }
  return paper.childElementCount ? paper : null;
}

// Excel: vẽ lại 14 hàng và 6 cột đầu của trang tính thứ nhất.
async function previewExcel(buffer) {
  const entries = zipEntries(buffer);
  const sheet = await zipXml(buffer, entries, "xl/worksheets/sheet1.xml");
  if (!sheet) return null;
  // Excel cất chữ ở một danh sách riêng, trong ô chỉ ghi số thứ tự.
  const shared = await zipXml(buffer, entries, "xl/sharedStrings.xml");
  const strings = shared ? tags(shared, "si").map((s) => tags(s, "t").map((t) => t.textContent).join("")) : [];
  const rows = [];
  for (const row of tags(sheet, "row").slice(0, 14)) {
    const cells = Array(6).fill("");
    for (const c of tags(row, "c")) {
      // Địa chỉ ô như B3: chữ cái là cột.
      const letters = (c.getAttribute("r") || "").replace(/\d/g, "");
      const col = letters.length === 1 ? letters.charCodeAt(0) - 65 : 99;
      if (col > 5) continue;
      const type = c.getAttribute("t");
      const value = tags(c, "v")[0];
      if (type === "inlineStr") cells[col] = tags(c, "t").map((t) => t.textContent).join("");
      else if (value) cells[col] = type === "s" ? strings[Number(value.textContent)] || "" : value.textContent;
    }
    rows.push(cells);
  }
  // Bỏ các cột trống ở bên phải, để cột có chữ được rộng hơn.
  const used = Math.max(0, ...rows.map((cells) => cells.findLastIndex((text) => text !== "") + 1));
  if (used === 0) return null;
  const table = el("table", "sheet");
  rows.forEach((cells) => {
    const tr = el("tr");
    cells.slice(0, used).forEach((text) => tr.append(el("td", "", text)));
    table.append(tr);
  });
  return table;
}

// PowerPoint: lấy chữ của trang chiếu đầu tiên.
async function previewSlide(buffer) {
  const xml = await zipXml(buffer, zipEntries(buffer), "ppt/slides/slide1.xml");
  if (!xml) return null;
  const slide = el("div", "slide");
  tags(xml, "p").map((p) => tags(p, "t").map((t) => t.textContent).join("").trim()).filter(Boolean).slice(0, 8)
    .forEach((text, i) => slide.append(el("p", i === 0 ? "strong" : "", text)));
  return slide.childElementCount ? slide : null;
}

// ---- Các loại còn lại ----
// PDF: nhờ thư viện PDF.js của Mozilla vẽ trang đầu. Thư viện đặt sẵn trong dự án nên không cần mạng.
let pdfLibrary = null;
async function previewPdf(buffer) {
  pdfLibrary = pdfLibrary || import("/js/vendor/pdf.min.js");
  const pdfjs = await pdfLibrary;
  pdfjs.GlobalWorkerOptions.workerSrc = "/js/vendor/pdf.worker.min.js";
  const task = pdfjs.getDocument({ data: buffer, isEvalSupported: false });
  try {
    const page = await (await task.promise).getPage(1);
    const viewport = page.getViewport({ scale: 640 / page.getViewport({ scale: 1 }).width });
    const canvas = el("canvas");
    canvas.width = viewport.width; canvas.height = viewport.height;
    await page.render({ canvasContext: canvas.getContext("2d"), viewport }).promise;
    return canvas;
  } finally { task.destroy(); }
}

async function previewImage(buffer, doc) {
  const img = el("img");
  img.alt = "";
  img.src = URL.createObjectURL(new Blob([buffer], { type: doc.content_type }));
  await img.decode();
  return img;
}

// Tệp chữ thì hiện mấy dòng đầu. Tệp zip thì liệt kê tên các tệp bên trong.
function previewText(buffer) {
  const text = new TextDecoder().decode(buffer.slice(0, 3000)).trim();
  return text ? el("pre", "paper", text) : null;
}
function previewZip(buffer) {
  return el("pre", "paper", [...zipEntries(buffer).keys()].slice(0, 20).join("\n"));
}

// Chọn cách vẽ theo đuôi tệp.
function previewMaker(doc) {
  const ext = doc.original_name.split(".").pop().toLowerCase();
  if (["jpg", "jpeg", "png", "gif", "webp"].includes(ext)) return previewImage;
  return { pdf: previewPdf, docx: previewWord, xlsx: previewExcel, pptx: previewSlide,
           txt: previewText, csv: previewText, md: previewText, zip: previewZip }[ext] || null;
}

// ---- Xếp hàng ----
// Mỗi lúc chỉ vẽ ba tài liệu, để không gửi dồn quá nhiều yêu cầu tới Nginx.
const waiting = [];
let running = 0;
function runNext() {
  if (running >= 3 || waiting.length === 0) return;
  running += 1;
  waiting.shift()().finally(() => { running -= 1; runNext(); });
}

async function drawPreview(box, doc, key, downloadPath) {
  // Thẻ đã bị thay bằng danh sách khác thì bỏ qua.
  if (!box.isConnected) return;
  try {
    const { download_url } = await api(downloadPath);
    const res = await fetch(download_url);
    if (!res.ok) return;
    const picture = await previewMaker(doc)(await res.arrayBuffer(), doc);
    if (!picture) return;
    previewCache.set(key, picture);
    box.replaceChildren(picture);
  } catch (_) {
    // Không vẽ được thì giữ nguyên biểu tượng, các nút của thẻ vẫn dùng bình thường.
  }
}

// Chỉ vẽ khi người dùng cuộn tới thẻ.
const watcher = new IntersectionObserver((items) => items.forEach((item) => {
  if (!item.isIntersecting) return;
  watcher.unobserve(item.target);
  waiting.push(item.target.startPreview);
  runNext();
}), { rootMargin: "200px" });

// Tạo khung xem trước cho một thẻ. Lúc đầu là biểu tượng lớn, vẽ xong thì thay bằng hình thật.
function previewBox(doc, key, downloadPath) {
  const box = el("div", "preview");
  if (previewCache.has(key)) { box.append(previewCache.get(key)); return box; }
  box.append(typeIcon(doc.category));
  if (previewMaker(doc) && doc.size_bytes <= PREVIEW_MAX_BYTES) {
    box.startPreview = () => drawPreview(box, doc, key, downloadPath);
    watcher.observe(box);
  }
  return box;
}
