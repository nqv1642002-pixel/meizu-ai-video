#!/usr/bin/env python3
"""Giao diện Web nhẹ chạy ngay trên trình duyệt Meizu 21 (không cần cài thêm framework)."""

from __future__ import annotations

import json
import mimetypes
import threading
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Dict, List

from config import get_output_dir
from main import run_pipeline
from script_gen import parse_plain_script

STATE: Dict = {
    "running": False,
    "logs": [],
    "last_result": None,
    "last_error": None,
}
STATE_LOCK = threading.Lock()

HTML_PAGE = """<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Meizu 21 AI Video Studio (16:9)</title>
<style>
  :root { --bg:#0b1120; --card:#131c31; --border:#253352; --text:#f1f5f9; --muted:#94a3b8; --accent:#38bdf8; --ok:#22c55e; --err:#ef4444; }
  * { box-sizing:border-box; }
  body { margin:0; font-family:system-ui,-apple-system,sans-serif; background:var(--bg); color:var(--text); padding:16px; }
  .wrap { max-width:720px; margin:0 auto; }
  h1 { font-size:20px; margin:0 0 4px; }
  .sub { color:var(--muted); font-size:13px; margin:0 0 16px; }
  .card { background:var(--card); border:1px solid var(--border); border-radius:14px; padding:16px; margin-bottom:14px; }
  label { display:block; font-size:13px; color:var(--muted); margin:10px 0 4px; }
  input, select, textarea { width:100%; background:#0f172a; color:var(--text); border:1px solid var(--border); border-radius:10px; padding:10px 12px; font-size:15px; }
  textarea { min-height:92px; resize:vertical; }
  .row { display:grid; grid-template-columns:1fr 1fr; gap:10px; }
  .tabs { display:flex; gap:8px; margin-bottom:10px; }
  .tab { flex:1; padding:9px; border-radius:10px; border:1px solid var(--border); background:#0f172a; color:var(--muted); font-weight:600; cursor:pointer; }
  .tab.active { background:var(--accent); color:#04111d; border-color:var(--accent); }
  button.primary { width:100%; margin-top:14px; padding:13px; border:0; border-radius:12px; background:linear-gradient(135deg,#38bdf8,#6366f1); color:#fff; font-size:16px; font-weight:700; cursor:pointer; }
  button.primary:disabled { opacity:.5; cursor:not-allowed; }
  pre { background:#020617; border:1px solid var(--border); border-radius:10px; padding:10px; font-size:12px; max-height:220px; overflow:auto; white-space:pre-wrap; margin:8px 0 0; }
  video { width:100%; aspect-ratio:16/9; border-radius:10px; background:#000; margin-top:10px; }
  .vid-item { display:flex; justify-content:space-between; align-items:center; padding:8px 0; border-bottom:1px solid var(--border); font-size:13px; }
  .vid-item:last-child { border-bottom:0; }
  a { color:var(--accent); text-decoration:none; }
  .badge { display:inline-block; padding:2px 8px; border-radius:999px; font-size:11px; background:#1e293b; color:var(--accent); }
</style>
</head>
<body>
<div class="wrap">
  <h1>🎬 AI Video Studio <span class="badge">16:9</span></h1>
  <p class="sub">Chạy trực tiếp trên Meizu 21 (Termux + Edge TTS + FFmpeg)</p>

  <div class="card">
    <div class="tabs">
      <button class="tab active" data-mode="topic" onclick="setMode('topic')">Từ chủ đề</button>
      <button class="tab" data-mode="script" onclick="setMode('script')">Dán kịch bản</button>
      <button class="tab" data-mode="demo" onclick="setMode('demo')">Chạy demo</button>
    </div>

    <div id="box-topic">
      <label>Chủ đề video (dùng GEMINI_API_KEY miễn phí)</label>
      <input id="topic" placeholder="Ví dụ: 5 mẹo dùng AI tiết kiệm 2 giờ mỗi ngày">
      <label>Số cảnh</label>
      <select id="scenes"><option>3</option><option>4</option><option selected>5</option><option>6</option><option>8</option></select>
    </div>

    <div id="box-script" style="display:none">
      <label>Tiêu đề video</label>
      <input id="title" placeholder="Tiêu đề video 16:9">
      <label>Kịch bản tiếng Việt (cách nhau 1 dòng trống cho mỗi cảnh)</label>
      <textarea id="scriptText" placeholder="Đoạn 1 (cảnh 1)...&#10;&#10;Đoạn 2 (cảnh 2)..."></textarea>
    </div>

    <div class="row">
      <div>
        <label>Giọng đọc tiếng Việt</label>
        <select id="voice">
          <option value="hoaimy">Nữ — Hoài My</option>
          <option value="namminh">Nam — Nam Minh</option>
        </select>
      </div>
      <div>
        <label>Nguồn hình ảnh</label>
        <select id="visuals">
          <option value="auto">Tự động (Miễn phí)</option>
          <option value="pollinations">Ảnh AI (Pollinations)</option>
          <option value="pexels">Stock Pexels</option>
          <option value="local">Nền điện ảnh offline</option>
        </select>
      </div>
    </div>

    <div class="row">
      <div>
        <label>Độ phân giải</label>
        <select id="hd">
          <option value="0">720p (nhanh)</option>
          <option value="1">1080p Full HD</option>
        </select>
      </div>
      <div>
        <label>Phụ đề</label>
        <select id="subs">
          <option value="1">Gắn sẵn vào video</option>
          <option value="0">Chỉ xuất file .srt</option>
        </select>
      </div>
    </div>

    <button id="goBtn" class="primary" onclick="startJob()">Sản xuất video 16:9</button>
  </div>

  <div class="card">
    <strong id="statusText">Sẵn sàng</strong>
    <pre id="logs">Chưa có tác vụ nào đang chạy.</pre>
    <div id="preview"></div>
  </div>

  <div class="card">
    <strong>Video đã tạo</strong>
    <div id="history" style="margin-top:6px;color:var(--muted);font-size:13px;">Đang tải...</div>
  </div>
</div>

<script>
let mode = 'topic';
function setMode(m) {
  mode = m;
  document.querySelectorAll('.tab').forEach(b => b.classList.toggle('active', b.dataset.mode === m));
  document.getElementById('box-topic').style.display = m === 'topic' ? 'block' : 'none';
  document.getElementById('box-script').style.display = m === 'script' ? 'block' : 'none';
}

async function startJob() {
  const payload = {
    mode,
    topic: document.getElementById('topic').value.trim(),
    scenes: Number(document.getElementById('scenes').value),
    title: document.getElementById('title').value.trim(),
    script_text: document.getElementById('scriptText').value.trim(),
    voice: document.getElementById('voice').value,
    visuals: document.getElementById('visuals').value,
    hd: document.getElementById('hd').value === '1',
    no_subs: document.getElementById('subs').value === '0'
  };
  document.getElementById('goBtn').disabled = true;
  const r = await fetch('/api/start', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(payload)});
  const data = await r.json();
  if (!r.ok) {
    alert(data.error || 'Có lỗi xảy ra');
    document.getElementById('goBtn').disabled = false;
  }
  poll();
}

async function poll() {
  const r = await fetch('/api/status');
  const s = await r.json();
  document.getElementById('goBtn').disabled = s.running;
  document.getElementById('statusText').textContent = s.running ? 'Đang sản xuất video...' : (s.last_error ? 'Có lỗi' : 'Sẵn sàng');
  document.getElementById('logs').textContent = (s.logs || []).join('\\n') || (s.last_error || 'Sẵn sàng.');
  if (s.last_result && !s.running) {
    const fn = s.last_result.video.split('/').pop();
    document.getElementById('preview').innerHTML =
      `<video controls src="/output/${encodeURIComponent(fn)}"></video>` +
      `<div style="margin-top:8px"><a href="/output/${encodeURIComponent(fn)}" download>⬇ Tải video (${s.last_result.size_mb} MB)</a></div>`;
  }
  if (s.running) setTimeout(poll, 1500);
  else loadHistory();
}

async function loadHistory() {
  const r = await fetch('/api/videos');
  const items = await r.json();
  const el = document.getElementById('history');
  if (!items.length) { el.textContent = 'Chưa có video nào.'; return; }
  el.innerHTML = items.map(v =>
    `<div class="vid-item"><span>${v.name} (${v.size_mb} MB)</span><a href="/output/${encodeURIComponent(v.name)}" download>Tải</a></div>`
  ).join('');
}
poll();
loadHistory();
</script>
</body>
</html>
"""


def _append_log(msg: str) -> None:
    with STATE_LOCK:
        STATE["logs"].append(msg)
        if len(STATE["logs"]) > 200:
            STATE["logs"] = STATE["logs"][-200:]


def _worker(payload: dict) -> None:
    try:
        mode = payload.get("mode", "demo")
        kwargs = {
            "voice_key": payload.get("voice", "hoaimy"),
            "visuals_mode": payload.get("visuals", "auto"),
            "hd": bool(payload.get("hd", False)),
            "no_subs": bool(payload.get("no_subs", False)),
            "log_fn": _append_log,
        }
        if mode == "demo":
            result = run_pipeline(demo=True, allow_offline_fallback=True, **kwargs)
        elif mode == "script":
            text = (payload.get("script_text") or "").strip()
            if not text:
                raise ValueError("Bạn chưa nhập kịch bản.")
            title = (payload.get("title") or "Video AI 16:9").strip()
            result = run_pipeline(script_data=parse_plain_script(text, title=title), **kwargs)
        else:
            topic = (payload.get("topic") or "").strip()
            if not topic:
                raise ValueError("Bạn chưa nhập chủ đề.")
            result = run_pipeline(topic=topic, num_scenes=int(payload.get("scenes", 5)), **kwargs)
        with STATE_LOCK:
            STATE["last_result"] = result
            STATE["last_error"] = None
    except Exception as exc:  # noqa: BLE001
        _append_log(f"LỖI: {exc}")
        with STATE_LOCK:
            STATE["last_error"] = str(exc)
    finally:
        with STATE_LOCK:
            STATE["running"] = False


class StudioHandler(BaseHTTPRequestHandler):
    def _send_json(self, obj, code: int = 200) -> None:
        raw = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, format: str, *args) -> None:  # noqa: A002
        return

    def do_GET(self) -> None:
        parsed = urllib.parse.urlparse(self.path)
        if parsed.path == "/":
            raw = HTML_PAGE.encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)
            return

        if parsed.path == "/api/status":
            with STATE_LOCK:
                self._send_json(dict(STATE))
            return

        if parsed.path == "/api/videos":
            out_dir = get_output_dir()
            items: List[dict] = []
            for f in sorted(out_dir.glob("*.mp4"), key=lambda p: p.stat().st_mtime, reverse=True):
                items.append({"name": f.name, "size_mb": round(f.stat().st_size / (1024 * 1024), 2)})
            self._send_json(items)
            return

        if parsed.path.startswith("/output/"):
            name = Path(urllib.parse.unquote(parsed.path[len("/output/"):])).name
            target = (get_output_dir() / name).resolve()
            if not target.is_file() or target.parent != get_output_dir().resolve():
                self.send_error(404)
                return
            ctype = mimetypes.guess_type(target.name)[0] or "application/octet-stream"
            data = target.read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(data)))
            self.send_header("Accept-Ranges", "none")
            self.end_headers()
            self.wfile.write(data)
            return

        self.send_error(404)

    def do_POST(self) -> None:
        if self.path != "/api/start":
            self.send_error(404)
            return
        with STATE_LOCK:
            if STATE["running"]:
                self._send_json({"error": "Đang có video khác được xuất, vui lòng đợi."}, code=409)
                return
        length = int(self.headers.get("Content-Length", "0"))
        payload = json.loads(self.rfile.read(length).decode("utf-8"))
        with STATE_LOCK:
            STATE["running"] = True
            STATE["logs"] = ["Bắt đầu tác vụ mới..."]
            STATE["last_error"] = None
            STATE["last_result"] = None
        threading.Thread(target=_worker, args=(payload,), daemon=True).start()
        self._send_json({"ok": True})


def start_server(host: str = "127.0.0.1", port: int = 8080) -> None:
    server = ThreadingHTTPServer((host, port), StudioHandler)
    print(f"\nGiao diện Web đã sẵn sàng tại: http://{host}:{port}")
    print("Mở Chrome trên Meizu 21 và truy cập địa chỉ trên. Nhấn Ctrl+C để dừng.\n")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nĐã dừng giao diện Web.")


if __name__ == "__main__":
    start_server()
