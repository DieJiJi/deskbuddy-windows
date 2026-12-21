"""零构建单文件 HTML / SVG 像素脸页面（无任何外部引用）。"""

from __future__ import annotations

_HTML_TEMPLATE = """<!DOCTYPE html>
<html lang="zh-CN">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>deskbuddy-windows</title>
<style>
  :root {
    --bg: #0f172a;
    --panel: #1e293b;
    --ink: #e2e8f0;
    --muted: #94a3b8;
    --accent: #38bdf8;
    --alert: #fb7185;
    --sign-bg: #fef3c7;
    --sign-ink: #451a03;
  }
  * { box-sizing: border-box; }
  html, body {
    margin: 0;
    padding: 0;
    height: 100%;
    background: var(--bg);
    color: var(--ink);
    font-family: ui-monospace, SFMono-Regular, Menlo, Consolas, monospace;
    display: flex;
    flex-direction: column;
    align-items: center;
    justify-content: center;
    gap: 16px;
  }
  .stage {
    position: relative;
    width: min(92vw, 460px);
    background: var(--panel);
    border: 2px solid #334155;
    border-radius: 18px;
    padding: 20px;
    display: flex;
    flex-direction: column;
    align-items: center;
    gap: 14px;
    box-shadow: 0 20px 50px rgba(0, 0, 0, 0.45);
  }
  .sign {
    width: 100%;
    min-height: 54px;
    background: var(--sign-bg);
    color: var(--sign-ink);
    border: 3px solid #92400e;
    border-radius: 10px;
    padding: 10px 14px;
    display: none;
    flex-direction: column;
    gap: 4px;
    animation: pop 180ms ease-out;
  }
  .sign.visible { display: flex; }
  .sign.alert {
    background: #ffe4e6;
    color: #881337;
    border-color: var(--alert);
  }
  .sign-app {
    font-size: 11px;
    font-weight: 700;
    letter-spacing: 0.04em;
    opacity: 0.8;
  }
  .sign-title {
    font-size: 15px;
    font-weight: 700;
  }
  .sign-body {
    font-size: 13px;
    line-height: 1.35;
    word-break: break-word;
  }
  @keyframes pop {
    from { transform: translateY(6px) scale(0.97); opacity: 0; }
    to { transform: translateY(0) scale(1); opacity: 1; }
  }
  svg.face {
    width: 280px;
    height: 220px;
    image-rendering: pixelated;
  }
  .hud {
    width: 100%;
    display: flex;
    justify-content: space-between;
    font-size: 12px;
    color: var(--muted);
    border-top: 1px solid #334155;
    padding-top: 10px;
  }
  .dot {
    display: inline-block;
    width: 8px;
    height: 8px;
    border-radius: 50%;
    background: #f59e0b;
    margin-right: 6px;
  }
  .dot.ok { background: #22c55e; }
  .dot.err { background: var(--alert); }
</style>
</head>
<body>
  <main class="stage">
    <section id="sign" class="sign" role="status" aria-live="polite">
      <div id="sign-app" class="sign-app"></div>
      <div id="sign-title" class="sign-title"></div>
      <div id="sign-body" class="sign-body"></div>
    </section>

    <svg class="face" viewBox="0 0 140 110" aria-label="deskbuddy pixel face">
      <!-- 像素脸外框 -->
      <rect x="14" y="10" width="112" height="90" rx="12" fill="#0b1220" stroke="#38bdf8" stroke-width="4" />
      <!-- 左眼白 -->
      <rect x="30" y="34" width="28" height="28" rx="4" fill="#e2e8f0" />
      <!-- 右眼白 -->
      <rect x="82" y="34" width="28" height="28" rx="4" fill="#e2e8f0" />
      <!-- 瞳孔（随 mouse 事件平移） -->
      <rect id="pupil-left" x="39" y="43" width="10" height="10" rx="2" fill="#0f172a" />
      <rect id="pupil-right" x="91" y="43" width="10" height="10" rx="2" fill="#0f172a" />
      <!-- 腮红 -->
      <rect x="24" y="68" width="12" height="6" rx="2" fill="#fb7185" opacity="0.45" />
      <rect x="104" y="68" width="12" height="6" rx="2" fill="#fb7185" opacity="0.45" />
      <!-- 嘴巴 -->
      <rect x="56" y="74" width="28" height="6" rx="2" fill="#38bdf8" />
    </svg>

    <footer class="hud">
      <span><span id="conn-dot" class="dot"></span><span id="conn-text">连接中...</span></span>
      <span id="hw-text">HW: --</span>
    </footer>
  </main>

<script>
(function () {
  const pupilL = document.getElementById("pupil-left");
  const pupilR = document.getElementById("pupil-right");
  const sign = document.getElementById("sign");
  const signApp = document.getElementById("sign-app");
  const signTitle = document.getElementById("sign-title");
  const signBody = document.getElementById("sign-body");
  const connDot = document.getElementById("conn-dot");
  const connText = document.getElementById("conn-text");
  const hwText = document.getElementById("hw-text");

  let signTimer = null;

  function setStatus(state, text) {
    connDot.className = "dot " + state;
    connText.textContent = text;
  }

  function moveEyes(nx, ny) {
    const cx = Math.max(0, Math.min(1, Number(nx) || 0.5));
    const cy = Math.max(0, Math.min(1, Number(ny) || 0.5));
    const ox = Math.round((cx - 0.5) * 14);
    const oy = Math.round((cy - 0.5) * 14);
    pupilL.setAttribute("x", String(39 + ox));
    pupilL.setAttribute("y", String(43 + oy));
    pupilR.setAttribute("x", String(91 + ox));
    pupilR.setAttribute("y", String(43 + oy));
  }

  function showSign(app, title, body, isAlert, ttlMs) {
    signApp.textContent = app || "";
    signTitle.textContent = title || "";
    signBody.textContent = body || "";
    sign.className = isAlert ? "sign visible alert" : "sign visible";
    if (signTimer) {
      clearTimeout(signTimer);
      signTimer = null;
    }
    const ms = Number(ttlMs) > 0 ? Number(ttlMs) : 10000;
    signTimer = setTimeout(function () {
      sign.className = "sign";
    }, ms);
  }

  function updateHardware(payload) {
    if (!payload) return;
    const cpu = payload.cpu_percent !== null && payload.cpu_percent !== undefined
      ? payload.cpu_percent + "%"
      : "null";
    const mem = payload.memory && payload.memory.percent !== null && payload.memory.percent !== undefined
      ? payload.memory.percent + "%"
      : "null";
    hwText.textContent = "CPU " + cpu + " | MEM " + mem;
  }

  function handleEvent(ev) {
    if (!ev || !ev.type) return;
    const p = ev.payload || {};
    if (ev.type === "state.snapshot") {
      if (p.latest && p.latest.mouse && p.latest.mouse.payload) {
        moveEyes(p.latest.mouse.payload.x, p.latest.mouse.payload.y);
      }
      if (p.latest && p.latest.hardware && p.latest.hardware.payload) {
        updateHardware(p.latest.hardware.payload);
      }
      if (p.notifications && p.notifications.length > 0) {
        const last = p.notifications[p.notifications.length - 1];
        if (last && last.payload) {
          showSign(last.payload.app, last.payload.title, last.payload.body, false, last.ttl_ms);
        }
      }
    } else if (ev.type === "mouse") {
      moveEyes(p.x, p.y);
    } else if (ev.type === "hardware") {
      updateHardware(p);
    } else if (ev.type === "notification") {
      showSign(p.app, p.title, p.body, false, ev.ttl_ms);
    } else if (ev.type === "alert") {
      showSign("ALERT", p.title || p.code || "告警", p.body || p.message || "", true, ev.ttl_ms);
    }
  }

  const es = new EventSource("/api/v1/events");
  es.onopen = function () { setStatus("ok", "已连接"); };
  es.onerror = function () { setStatus("err", "重连中..."); };

  ["state.snapshot", "mouse", "hardware", "media", "notification", "alert"].forEach(function (type) {
    es.addEventListener(type, function (msg) {
      try {
        handleEvent(JSON.parse(msg.data));
      } catch (e) {
        // 忽略损坏帧
      }
    });
  });
})();
</script>
</body>
</html>
"""


def render_html() -> str:
    """返回单文件 HTML 页面字符串。"""
    return _HTML_TEMPLATE
