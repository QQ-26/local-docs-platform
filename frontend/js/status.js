// Điều khiển trang trạng thái hệ thống. Cứ 5 giây trang này tự hỏi thăm từng thành phần rồi vẽ lại
// bảng. Trình duyệt hỏi trực tiếp từng nơi, không qua một dịch vụ trung gian, nên không có một điểm
// hỏng làm mất cả trang.

// Bốn trạng thái và chữ hiện ra tương ứng.
const LABELS = { up: "Hoạt động", degraded: "Chưa sẵn sàng", down: "Không phản hồi", unknown: "Không rõ" };

// Gọi thử một địa chỉ và đo thời gian. Quá 3 giây không trả lời thì coi như hỏng.
async function probe(url) {
  const t0 = performance.now();
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 3000);
  try {
    const res = await fetch(url, { cache: "no-store", signal: ctrl.signal });
    let data = null;
    try { data = await res.json(); } catch (_) {  }
    return { ok: res.ok, status: res.status, data, ms: Math.round(performance.now() - t0) };
  } catch (_) {
    return { ok: false, status: 0, data: null, ms: null };
  } finally { clearTimeout(timer); }
}

function fmtUptime(s) {
  if (s == null) return "";
  const h = Math.floor(s / 3600), m = Math.floor((s % 3600) / 60);
  return h > 0 ? `${h} giờ ${m} phút` : `${m} phút ${s % 60} giây`;
}

// Mã 200 là hoạt động. Mã 503 là còn sống nhưng chưa sẵn sàng. Còn lại là không phản hồi.
function serviceState(r) { return r.ok ? "up" : r.status === 503 ? "degraded" : "down"; }

// Vẽ một dòng của bảng.
function row(name, state, ms, detail) {
  const tr = document.createElement("tr");
  const tdName = document.createElement("td"); tdName.textContent = name;
  const tdState = document.createElement("td");
  const badge = document.createElement("span");
  badge.className = `badge ${state}`; badge.textContent = LABELS[state];
  tdState.append(badge);
  const tdMs = document.createElement("td"); tdMs.textContent = ms == null ? "—" : `${ms} ms`;
  const tdDetail = document.createElement("td"); tdDetail.textContent = detail; tdDetail.className = "muted";
  tr.append(tdName, tdState, tdMs, tdDetail);
  return tr;
}

// Hỏi ba địa chỉ cùng một lúc.
async function refresh() {
  const [gw, auth, files] = await Promise.all([
    probe("/healthz"), probe("/api/auth/health/ready"), probe("/api/files/health/ready"),
  ]);
  // Tình trạng của PostgreSQL và MinIO lấy từ câu trả lời của hai dịch vụ, vì trình duyệt không hỏi
  // thẳng cơ sở dữ liệu được.
  const dep = (r, name) => r.data && r.data.dependencies && r.data.dependencies[name];
  const db = dep(auth, "database") || dep(files, "database");
  const st = dep(files, "storage");
  const svcDetail = (r) => (r.data ? `uptime ${fmtUptime(r.data.uptime_seconds)} · ${r.data.instance}` : `HTTP ${r.status || "—"}`);

  const rows = [
    row("Gateway (Nginx)", gw.ok ? "up" : "down", gw.ms, gw.ok ? "Đang nhận request" : "Không phản hồi"),
    row("auth-service", serviceState(auth), auth.ms, svcDetail(auth)),
    row("file-service", serviceState(files), files.ms, svcDetail(files)),
    row("PostgreSQL", db ? db.status : "unknown", db && db.latency_ms,
        db ? (db.status === "up" ? "Kết nối tốt" : `Mất kết nối (${db.error || ""})`) : "Không có service nào báo cáo"),
    row("MinIO", st ? st.status : "unknown", st && st.latency_ms,
        st ? (st.status === "up" ? "Bucket truy cập được" : "Mất kết nối") : "file-service không phản hồi"),
  ];
  document.getElementById("rows").replaceChildren(...rows);
  document.getElementById("updated").textContent = new Date().toLocaleTimeString("vi-VN");
}

// Chạy ngay một lần, sau đó lặp lại mỗi 5000 mili giây.
refresh();
setInterval(refresh, 5000);
