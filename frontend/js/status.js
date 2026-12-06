// Trang trạng thái: gọi TRỰC TIẾP từng thành phần (không qua một service tổng hợp → không có điểm lỗi đơn)
const LABELS = { up: "Hoạt động", degraded: "Chưa sẵn sàng", down: "Không phản hồi", unknown: "Không rõ" };

async function probe(url) {
  const t0 = performance.now();
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), 3000);
  try {
    const res = await fetch(url, { cache: "no-store", signal: ctrl.signal });
    let data = null;
    try { data = await res.json(); } catch (_) { /* /healthz trả text */ }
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

// 200 = up · 503 (service tự trả) = còn sống nhưng chưa sẵn sàng · 502/không kết nối = chết
function serviceState(r) { return r.ok ? "up" : r.status === 503 ? "degraded" : "down"; }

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

async function refresh() {
  const [gw, auth, files] = await Promise.all([
    probe("/healthz"), probe("/api/auth/health/ready"), probe("/api/files/health/ready"),
  ]);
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

refresh();
setInterval(refresh, 5000);
