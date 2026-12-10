/* Interactive Constellation Atlas powered by /api/explorer/constellations */

import { apiFetch } from './api.js';
import { escapeHtml } from './main.js';

let constellations = [];
let activeIdx = 0;

function drawConstellation() {
  const canvas = document.getElementById('constellation-canvas');
  const activeConst = constellations[activeIdx];
  if (!canvas || !activeConst) return;

  const rect = canvas.getBoundingClientRect();
  const dpr = window.devicePixelRatio || 1;
  canvas.width = Math.round(rect.width * dpr);
  canvas.height = Math.round(rect.height * dpr);

  const ctx = canvas.getContext('2d');
  const w = canvas.width;
  const h = canvas.height;
  ctx.clearRect(0, 0, w, h);

  const stars = activeConst.key_stars || [];
  if (!stars.length) return;

  const ra0 = activeConst.center_ra_deg;
  const dec0 = activeConst.center_dec_deg;
  const cosDec0 = Math.cos((dec0 * Math.PI) / 180);

  const raw = stars.map((st) => {
    let dRa = st.ra_deg - ra0;
    if (dRa > 180) dRa -= 360;
    if (dRa < -180) dRa += 360;
    return {
      ...st,
      x: -dRa * cosDec0,
      y: -(st.dec_deg - dec0),
    };
  });

  const xs = raw.map((p) => p.x);
  const ys = raw.map((p) => p.y);
  const minX = Math.min(...xs), maxX = Math.max(...xs);
  const minY = Math.min(...ys), maxY = Math.max(...ys);
  const span = Math.max(maxX - minX, maxY - minY, 6);
  const scale = Math.min(w, h) * 0.58 / span;
  const cx = (minX + maxX) / 2;
  const cy = (minY + maxY) / 2;

  const pts = {};
  for (const p of raw) {
    pts[p.hip] = {
      ...p,
      px: w / 2 + (p.x - cx) * scale,
      py: h / 2 + (p.y - cy) * scale,
    };
  }

  // Equatorial coordinate grid & astrolabe circle
  ctx.strokeStyle = 'rgba(148, 175, 255, 0.06)';
  ctx.lineWidth = 1;
  for (let gx = 0; gx < w; gx += 64 * dpr) {
    ctx.beginPath(); ctx.moveTo(gx, 0); ctx.lineTo(gx, h); ctx.stroke();
  }
  for (let gy = 0; gy < h; gy += 64 * dpr) {
    ctx.beginPath(); ctx.moveTo(0, gy); ctx.lineTo(w, gy); ctx.stroke();
  }
  ctx.beginPath();
  ctx.strokeStyle = 'rgba(125, 211, 252, 0.12)';
  ctx.arc(w / 2, h / 2, Math.min(w, h) * 0.42, 0, Math.PI * 2);
  ctx.stroke();

  if (document.getElementById('const-show-lines')?.checked) {
    ctx.strokeStyle = 'rgba(125, 211, 252, 0.65)';
    ctx.lineWidth = 2 * dpr;
    for (const [h1, h2] of activeConst.lines || []) {
      const p1 = pts[h1];
      const p2 = pts[h2];
      if (!p1 || !p2) continue;
      ctx.beginPath();
      ctx.moveTo(p1.px, p1.py);
      ctx.lineTo(p2.px, p2.py);
      ctx.stroke();
    }
  }

  const showLabels = document.getElementById('const-show-labels')?.checked;
  for (const p of Object.values(pts)) {
    const r = Math.max(3, 6.4 - (p.mag || 2) * 0.85) * dpr;
    const isWarm = /Betelgeuse|Antares|Aldebaran|Arcturus|Gacrux|Dubhe/i.test(p.name);
    const halo = isWarm ? 'rgba(244, 201, 116, 0.55)' : 'rgba(125, 211, 252, 0.55)';

    const grad = ctx.createRadialGradient(p.px, p.py, 0, p.px, p.py, r * 2.8);
    grad.addColorStop(0, '#ffffff');
    grad.addColorStop(0.4, halo);
    grad.addColorStop(1, 'rgba(56, 189, 248, 0)');
    ctx.fillStyle = grad;
    ctx.beginPath(); ctx.arc(p.px, p.py, r * 2.8, 0, Math.PI * 2); ctx.fill();

    ctx.beginPath(); ctx.arc(p.px, p.py, r * 0.62, 0, Math.PI * 2);
    ctx.fillStyle = '#ffffff'; ctx.fill();

    if (showLabels) {
      ctx.font = `500 ${11.5 * dpr}px "Plus Jakarta Sans", sans-serif`;
      ctx.fillStyle = '#f1f5f9';
      ctx.fillText(`${p.name} (${p.mag})`, p.px + r + 5 * dpr, p.py + 4 * dpr);
    }
  }
}

function renderPillRail() {
  const rail = document.getElementById('const-pill-rail');
  if (!rail) return;
  rail.innerHTML = constellations
    .map(
      (c, i) => `
      <button class="const-pill ${i === activeIdx ? 'active' : ''}" data-idx="${i}" type="button">
        ${escapeHtml(c.name)} <span style="opacity:0.65;">${escapeHtml(c.iau_code)}</span>
      </button>
    `
    )
    .join('');

  rail.querySelectorAll('.const-pill').forEach((btn) => {
    btn.addEventListener('click', () => {
      selectConstellation(Number(btn.dataset.idx));
    });
  });
}

function selectConstellation(idx) {
  activeIdx = idx;
  const c = constellations[idx];
  const select = document.getElementById('constellation-select');
  if (select) select.value = String(idx);
  renderPillRail();

  document.getElementById('const-title').textContent = `${c.name} (${c.iau_code})`;
  document.getElementById('const-meta').innerHTML = `
    <div style="display:flex;flex-wrap:wrap;gap:0.45rem;margin-bottom:0.8rem;">
      <span class="badge badge-info">${escapeHtml(c.hemisphere || '—')}</span>
      <span class="badge badge-gold">Best Month: ${escapeHtml(c.best_month || '—')}</span>
      <span class="badge badge-info">${c.area_sq_deg ?? '—'} sq deg</span>
    </div>
    <p class="page-subtitle" style="font-size:0.88rem;margin-bottom:0.75rem;">
      <strong>Meaning:</strong> ${escapeHtml(c.english_meaning || '—')} · <strong>Genitive:</strong> ${escapeHtml(c.latin_genitive || '—')}
    </p>
    <p style="font-size:0.9rem;color:var(--text-secondary);margin:0;">${escapeHtml(c.mythology_summary || '')}</p>
  `;

  document.getElementById('const-stars-list').innerHTML = (c.key_stars || [])
    .map(
      (s) => `
      <div style="display:flex;justify-content:space-between;padding:0.48rem 0;border-bottom:1px solid var(--border-subtle);font-size:0.85rem;">
        <div><strong>${escapeHtml(s.name)}</strong> <span style="color:var(--text-muted);">(${escapeHtml(s.bayer)})</span></div>
        <div class="mono">HIP ${s.hip} · Mag ${s.mag}</div>
      </div>
    `
    )
    .join('');

  drawConstellation();
}

async function init() {
  const res = await apiFetch('/api/explorer/constellations');
  constellations = res.constellations || [];
  const select = document.getElementById('constellation-select');
  select.innerHTML = constellations
    .map((c, idx) => `<option value="${idx}">${escapeHtml(c.name)} (${escapeHtml(c.iau_code)})</option>`)
    .join('');

  select.addEventListener('change', () => selectConstellation(Number(select.value)));
  document.getElementById('const-show-lines')?.addEventListener('change', drawConstellation);
  document.getElementById('const-show-labels')?.addEventListener('change', drawConstellation);
  window.addEventListener('resize', drawConstellation);

  if (constellations.length) selectConstellation(0);
}

document.addEventListener('DOMContentLoaded', () => {
  init().catch(console.error);
});
