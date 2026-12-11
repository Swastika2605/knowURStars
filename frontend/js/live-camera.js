/* Browser camera access, device switching, WebSocket streaming, and live Canvas overlay */

import { renderCameraMonitor, renderLiveIdentification } from './camera-monitor.js?v=2';
import { uploadWithProgress } from './api.js';
import { escapeHtml } from './main.js';

let mediaStream = null;
let ws = null;
let sendTimer = null;
const captureCanvas = document.createElement('canvas');

function showError(msg) {
  const el = document.getElementById('live-error');
  if (!el) return;
  if (!msg) {
    el.classList.add('hidden');
    el.textContent = '';
  } else {
    el.textContent = msg;
    el.classList.remove('hidden');
  }
}

async function populateCameras() {
  if (!navigator.mediaDevices?.enumerateDevices) return;
  const devices = await navigator.mediaDevices.enumerateDevices();
  const cams = devices.filter((d) => d.kind === 'videoinput');
  const select = document.getElementById('camera-select');
  if (!select) return;
  const prev = select.value;
  select.innerHTML = cams.length
    ? cams.map((c, idx) => `<option value="${escapeHtml(c.deviceId)}">${escapeHtml(c.label || `Camera ${idx + 1}`)}</option>`).join('')
    : '<option value="">Default Camera</option>';
  if (prev && cams.some((c) => c.deviceId === prev)) {
    select.value = prev;
  }
}

function drawLiveOverlay(payload) {
  const overlay = document.getElementById('live-overlay-canvas');
  const video = document.getElementById('live-video');
  if (!overlay || !video) return;

  const w = payload.frame_width || video.videoWidth || 640;
  const h = payload.frame_height || video.videoHeight || 480;
  overlay.width = w;
  overlay.height = h;
  const ctx = overlay.getContext('2d');
  ctx.clearRect(0, 0, w, h);

  if (payload.identification_paused || !(payload.detected_stars || []).length) return;

  const pm = payload.primary_match;
  if (payload.identified && pm?.overlay_lines?.length) {
    ctx.strokeStyle = 'rgba(56, 189, 248, 0.85)';
    ctx.lineWidth = 2;
    for (const line of pm.overlay_lines) {
      ctx.beginPath();
      ctx.moveTo(line.from_x, line.from_y);
      ctx.lineTo(line.to_x, line.to_y);
      ctx.stroke();
    }
    ctx.font = '600 18px "Cormorant Garamond", Georgia, serif';
    ctx.fillStyle = '#e8c476';
    ctx.fillText(`${pm.name} (${pm.iau_code})`, pm.overlay_lines[0].from_x, Math.max(22, pm.overlay_lines[0].from_y - 12));
  }

  for (const st of payload.detected_stars || []) {
    ctx.beginPath();
    ctx.arc(st.x, st.y, st.confirmed_name ? 7 : 4, 0, Math.PI * 2);
    ctx.strokeStyle = st.confirmed_name ? '#38bdf8' : 'rgba(165, 180, 252, 0.75)';
    ctx.lineWidth = 1.5;
    ctx.stroke();
    if (st.confirmed_name) {
      ctx.font = '12px "Plus Jakarta Sans", sans-serif';
      ctx.fillStyle = '#f8fafc';
      ctx.fillText(st.confirmed_name, st.x + 9, st.y + 4);
    }
  }
}

function startStreamingFrames() {
  const video = document.getElementById('live-video');
  const wsPill = document.getElementById('ws-status-pill');
  const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
  ws = new WebSocket(`${proto}//${window.location.host}/ws/live-sky`);

  ws.onopen = () => {
    wsPill.textContent = 'WebSocket: Connected';
    sendTimer = setInterval(() => {
      if (!video || video.readyState < 2 || ws?.readyState !== WebSocket.OPEN) return;
      const targetW = Math.min(800, video.videoWidth || 640);
      const scale = targetW / (video.videoWidth || 640);
      const targetH = Math.round((video.videoHeight || 480) * scale);
      captureCanvas.width = targetW;
      captureCanvas.height = targetH;
      const ctx = captureCanvas.getContext('2d');
      ctx.drawImage(video, 0, 0, targetW, targetH);
      const dataUrl = captureCanvas.toDataURL('image/jpeg', 0.78);
      ws.send(JSON.stringify({ frame: dataUrl }));
    }, 750);
  };

  ws.onmessage = (evt) => {
    const payload = JSON.parse(evt.data);
    if (payload.error) {
      showError(payload.error);
      return;
    }
    if (payload.skipped) return;
    document.getElementById('latency-pill').textContent = `${payload.processing_ms ?? '—'} ms`;
    renderCameraMonitor(document.getElementById('camera-monitor-panel'), payload);
    renderLiveIdentification(document.getElementById('live-ident-panel'), payload);
    drawLiveOverlay(payload);
  };

  ws.onerror = () => {
    wsPill.textContent = 'WebSocket: Error';
  };
  ws.onclose = () => {
    wsPill.textContent = 'WebSocket: Closed';
  };
}

async function startCamera() {
  showError(null);
  stopCamera();
  if (!navigator.mediaDevices?.getUserMedia) {
    showError('Camera API is unavailable in this browser context.');
    return;
  }

  const deviceId = document.getElementById('camera-select')?.value;
  const constraints = {
    video: deviceId
      ? { deviceId: { exact: deviceId }, width: { ideal: 1280 }, height: { ideal: 720 } }
      : { facingMode: { ideal: 'environment' }, width: { ideal: 1280 }, height: { ideal: 720 } },
    audio: false,
  };

  try {
    mediaStream = await navigator.mediaDevices.getUserMedia(constraints);
    const video = document.getElementById('live-video');
    video.srcObject = mediaStream;
    await populateCameras();

    document.getElementById('start-cam-btn').disabled = true;
    document.getElementById('stop-cam-btn').disabled = false;
    document.getElementById('capture-save-btn').disabled = false;

    startStreamingFrames();
  } catch (err) {
    showError(`Camera access denied or unavailable: ${err.message}`);
  }
}

function stopCamera() {
  if (sendTimer) {
    clearInterval(sendTimer);
    sendTimer = null;
  }
  if (ws) {
    ws.close();
    ws = null;
  }
  if (mediaStream) {
    mediaStream.getTracks().forEach((t) => t.stop());
    mediaStream = null;
  }
  const video = document.getElementById('live-video');
  if (video) video.srcObject = null;

  document.getElementById('start-cam-btn').disabled = false;
  document.getElementById('stop-cam-btn').disabled = true;
  document.getElementById('capture-save-btn').disabled = true;
}

async function captureAndSaveFrame() {
  const video = document.getElementById('live-video');
  if (!video || video.readyState < 2) return;
  captureCanvas.width = video.videoWidth;
  captureCanvas.height = video.videoHeight;
  captureCanvas.getContext('2d').drawImage(video, 0, 0);

  captureCanvas.toBlob(async (blob) => {
    if (!blob) return;
    const fd = new FormData();
    fd.append('file', blob, `live_capture_${Date.now()}.jpg`);
    try {
      const res = await uploadWithProgress('/api/images/upload', fd);
      window.location.href = `/pages/results.html?id=${res.observation_id}`;
    } catch (err) {
      showError(err.message);
    }
  }, 'image/jpeg', 0.92);
}

document.addEventListener('DOMContentLoaded', () => {
  populateCameras().catch(() => {});
  document.getElementById('start-cam-btn')?.addEventListener('click', startCamera);
  document.getElementById('stop-cam-btn')?.addEventListener('click', stopCamera);
  document.getElementById('capture-save-btn')?.addEventListener('click', captureAndSaveFrame);
  document.getElementById('camera-select')?.addEventListener('change', () => {
    if (mediaStream) startCamera();
  });
});
