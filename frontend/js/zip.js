// Gói nhiều tệp thành một tệp zip ngay trên trình duyệt, để người dùng tải nhiều tài liệu hoặc cả thư mục trong một lần.
//
// Làm ở trình duyệt thì nội dung tệp vẫn đi thẳng từ kho MinIO về máy người dùng, file-service không phải
// chuyển hộ. Tệp chỉ được xếp vào gói chứ không nén thêm, vì PDF, ảnh và tệp Office vốn đã nén sẵn.

// Bảng tính sẵn để tính CRC-32, con số kiểm tra mà định dạng zip bắt buộc phải có cho từng tệp.
const CRC_TABLE = new Uint32Array(256).map((_, n) => {
  for (let k = 0; k < 8; k += 1) n = n & 1 ? 0xedb88320 ^ (n >>> 1) : n >>> 1;
  return n;
});
function crc32(bytes) {
  let crc = 0xffffffff;
  for (let i = 0; i < bytes.length; i += 1) crc = CRC_TABLE[(crc ^ bytes[i]) & 0xff] ^ (crc >>> 8);
  return (crc ^ 0xffffffff) >>> 0;
}

// Ghép các con số thành dãy byte. Mỗi phần tử gồm số byte và giá trị.
function pack(fields) {
  const view = new DataView(new ArrayBuffer(fields.reduce((sum, [size]) => sum + size, 0)));
  let pos = 0;
  fields.forEach(([size, value]) => {
    if (size === 2) view.setUint16(pos, value, true);
    else view.setUint32(pos, value, true);
    pos += size;
  });
  return view.buffer;
}

// Thay các ký tự mà Windows không cho đặt trong tên. Dấu chấm hoặc khoảng trắng ở cuối cũng bị thay, nhờ đó
// một thư mục tên là ".." không thể làm tệp bị giải nén ra ngoài chỗ người dùng chọn.
function safeName(name) { return name.replace(/[\\/:*?"<>|\u0000-\u001f]/g, "_").replace(/[. ]+$/, (end) => "_".repeat(end.length)); }
// Làm sạch từng đoạn của đường đi, ví dụ Đồ án/Báo cáo.
function safePath(path) { return path.split("/").map(safeName).join("/"); }

// Hai tệp trùng tên trong cùng thư mục thì tệp sau thành "ten (2).pdf", để lúc giải nén không đè lên nhau.
function uniqueName(name, folder, used) {
  const prefix = folder ? `${safePath(folder)}/` : "";
  const safe = safeName(name);
  const dot = safe.lastIndexOf(".");
  const [base, ext] = dot > 0 ? [safe.slice(0, dot), safe.slice(dot)] : [safe, ""];
  let result = prefix + safe;
  for (let n = 2; used.has(result.toLowerCase()); n += 1) result = `${prefix}${base} (${n})${ext}`;
  used.add(result.toLowerCase());
  return result;
}

// Tạo gói zip từ danh sách gồm tên, nội dung và thư mục chứa tệp nếu có. Cấu trúc: từng tệp kèm phần đầu của
// nó, sau cùng là mục lục. folders là các thư mục cần có trong gói, kể cả thư mục trống.
function makeZip(files, folders = []) {
  const now = new Date();
  const time = (now.getHours() << 11) | (now.getMinutes() << 5) | (now.getSeconds() >> 1);
  const date = ((now.getFullYear() - 1980) << 9) | ((now.getMonth() + 1) << 5) | now.getDate();
  // Ghi nhận tên các thư mục trước, để tệp trùng tên với một thư mục cũng được đánh số.
  const used = new Set(folders.map((path) => safePath(path).toLowerCase()));
  // Trong tệp zip, thư mục là một mục rỗng có tên kết thúc bằng dấu gạch chéo.
  const entries = [
    ...folders.map((path) => ({ path: `${safePath(path)}/`, data: new ArrayBuffer(0) })),
    ...files.map(({ name, folder, data }) => ({ path: uniqueName(name, folder, used), data })),
  ];
  const body = [];
  const index = [];
  let offset = 0;
  let indexSize = 0;
  entries.forEach(({ path, data }) => {
    const nameBytes = new TextEncoder().encode(path);
    // 0x0800 báo rằng tên tệp viết bằng UTF-8, nhờ đó tên tiếng Việt không bị lỗi chữ.
    const common = [[2, 20], [2, 0x0800], [2, 0], [2, time], [2, date], [4, crc32(new Uint8Array(data))],
                    [4, data.byteLength], [4, data.byteLength], [2, nameBytes.length], [2, 0]];
    const header = pack([[4, 0x04034b50], ...common]);
    const entry = pack([[4, 0x02014b50], [2, 20], ...common, [2, 0], [2, 0], [2, 0], [4, 0], [4, offset]]);
    body.push(header, nameBytes, data);
    index.push(entry, nameBytes);
    offset += header.byteLength + nameBytes.length + data.byteLength;
    indexSize += entry.byteLength + nameBytes.length;
  });
  const end = pack([[4, 0x06054b50], [2, 0], [2, 0], [2, entries.length], [2, entries.length], [4, indexSize], [4, offset], [2, 0]]);
  return new Blob([...body, ...index, end], { type: "application/zip" });
}

// Lưu một khối dữ liệu thành tệp trong thư mục Tải xuống.
function saveBlob(blob, name) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = name;
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 60000);
}
