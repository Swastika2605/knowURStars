/* Vanilla JS Canvas bar chart visualizations powered by /api/analytics/overview */

import { apiFetch } from './api.js';
import { escapeHtml } from './main.js';

function drawBarChart(canvasId, items, color = '#6366f1') {
  const canvas = document.getElementById(canvasId);
  if (!canvas) return;
  const rect = canvas.getBoundingClientRect();
  const dpr = window.devicePixelRatio || 1;
  canvas.width = Math.max(360, Math.round(rect.width * dpr));
  canvas.height = Math.round(240 * dpr);

  const ctx = canvas.getContext('2d');
  const w = canvas.width;
  const h = canvas.height;
  ctx.clearRect(0, 0, w, h);

  if (!items || !items.length) {
    ctx.fillStyle = '#94a3b8';
    ctx.font = `${13 * dpr}px Inter, sans-serif`;
    ctx.fillText('No matching astronomical records for current filter.', 20 * dpr, h / 2);
    return;
  }

  const pad = { top: 28 * dpr, right: 16 * dpr, bottom: 44 * dpr, left: 48 * dpr };
  const plotW = w - pad.left - pad.right;
  const plotH = h - pad.top - pad.bottom;
  const maxVal = Math.max(...items.map((i) => Number(i.value || 0)), 1);

  // Subtle horizontal reference gridlines
  ctx.save();
  ctx.strokeStyle = 'rgba(148, 175, 255, 0.08)';
  ctx.lineWidth = 1 * dpr;
  ctx.setLineDash([3 * dpr, 4 * dpr]);
  for (let i = 1; i <= 3; i++) {
    const gy = pad.top + (plotH * i) / 4;
    ctx.beginPath();
    ctx.moveTo(pad.left, gy);
    ctx.lineTo(pad.left + plotW, gy);
    ctx.stroke();
  }
  ctx.restore();

  ctx.strokeStyle = 'rgba(148, 175, 255, 0.22)';
  ctx.lineWidth = 1 * dpr;
  ctx.beginPath();
  ctx.moveTo(pad.left, pad.top);
  ctx.lineTo(pad.left, pad.top + plotH);
  ctx.lineTo(pad.left + plotW, pad.top + plotH);
  ctx.stroke();

  const barStep = plotW / items.length;
  const barW = Math.max(12 * dpr, barStep * 0.56);

  items.forEach((item, idx) => {
    const val = Number(item.value || 0);
    const barH = (val / maxVal) * plotH;
    const x = pad.left + idx * barStep + (barStep - barW) / 2;
    const y = pad.top + plotH - barH;

    const grad = ctx.createLinearGradient(x, y, x, y + barH);
    grad.addColorStop(0, color);
    grad.addColorStop(1, 'rgba(15, 23, 49, 0.45)');
    ctx.fillStyle = grad;

    const r = Math.min(5 * dpr, barW / 2, barH);
    ctx.beginPath();
    ctx.moveTo(x, y + barH);
    ctx.lineTo(x, y + r);
    ctx.quadraticCurveTo(x, y, x + r, y);
    ctx.lineTo(x + barW - r, y);
    ctx.quadraticCurveTo(x + barW, y, x + barW, y + r);
    ctx.lineTo(x + barW, y + barH);
    ctx.closePath();
    ctx.fill();

    ctx.fillStyle = '#f8fafc';
    ctx.font = `600 ${10.5 * dpr}px "IBM Plex Mono", monospace`;
    ctx.textAlign = 'center';
    ctx.fillText(val.toLocaleString(), x + barW / 2, Math.max(pad.top + 10 * dpr, y - 6 * dpr));

    ctx.fillStyle = '#94a3b8';
    ctx.font = `${10 * dpr}px "Plus Jakarta Sans", sans-serif`;
    const lbl = String(item.label).slice(0, 15);
    ctx.fillText(lbl, x + barW / 2, pad.top + plotH + 18 * dpr);
  });
}

let cachedAnalyticsData = null;

function renderChartsFromData(data) {
  if (!data) return;
  drawBarChart('chart-magnitude', data.magnitude_distribution || [], '#6366f1');
  drawBarChart('chart-distance', data.distance_distribution || [], '#38bdf8');
  drawBarChart('chart-spectral', (data.spectral_distribution || []).slice(0, 8), '#a78bfa');
  drawBarChart(
    'chart-catalogue',
    (data.catalogue_counts || []).map((c) => ({ label: c.catalogue_name || c.catalogue_code, value: c.record_count })),
    '#f4c974'
  );
}

async function loadAnalytics() {
  const cat = document.getElementById('analytics-cat')?.value || '';
  const spec = document.getElementById('analytics-spec')?.value || '';
  const qs = new URLSearchParams();
  if (cat) qs.set('catalogue', cat);
  if (spec) qs.set('spectral_class', spec);

  const data = await apiFetch(`/api/analytics/overview?${qs.toString()}`);
  cachedAnalyticsData = data;
  const s = data.summary || {};

  document.getElementById('kpi-total-stars').textContent = (s.total_catalogued_stars ?? 0).toLocaleString();
  document.getElementById('kpi-constellations').textContent = (s.constellations_covered ?? 0).toLocaleString();
  document.getElementById('kpi-total-obs').textContent = (s.total_observations_analyzed ?? 0).toLocaleString();
  document.getElementById('kpi-success-obs').textContent = (s.successful_identifications ?? 0).toLocaleString();

  renderChartsFromData(data);

  const brightBody = document.getElementById('brightest-stars-tbody');
  const brightRows = data.brightest_stars || [];
  brightBody.innerHTML = brightRows.length
    ? brightRows
        .map(
          (r) => `
        <tr>
          <td><a href="/pages/star-explorer.html?star_id=${r.star_id}" style="color:var(--accent-cyan);font-weight:600;">${escapeHtml(r.canonical_name || r.primary_source_id)}</a></td>
          <td>${r.constellation_iau ? `<span class="badge badge-gold">${escapeHtml(r.constellation_iau)}</span>` : '—'}</td>
          <td class="mono">${r.apparent_mag != null ? Number(r.apparent_mag).toFixed(2) : '—'}</td>
          <td class="mono">${r.distance_ly != null ? Number(r.distance_ly).toFixed(1) : '—'}</td>
          <td class="mono">${escapeHtml(r.spectral_type || 'Unavailable')}</td>
        </tr>
      `
        )
        .join('')
    : '<tr><td colspan="5" style="color:var(--text-muted);">No matching stars found.</td></tr>';

  const obsEl = document.getElementById('obs-insights-body');
  const topConst = (data.top_constellations || [])
    .map((c) => `<span class="badge badge-info">${escapeHtml(c.iau_code)}: ${c.count}</span>`)
    .join(' ');
  const issues = (data.quality_issues || [])
    .map((i) => `<span class="badge badge-warn">${escapeHtml(i.issue)}: ${i.count}</span>`)
    .join(' ');

  obsEl.innerHTML = `
    <div style="margin-bottom:0.85rem;">
      <div class="kpi-label" style="margin-bottom:0.4rem;">Most Frequently Identified Constellations</div>
      <div>${topConst || '<span style="color:var(--text-muted);font-size:0.86rem;">No identified observations yet. Upload or explore a sky photo to populate.</span>'}</div>
    </div>
    <div>
      <div class="kpi-label" style="margin-bottom:0.4rem;">Observed Sky-Quality Challenges</div>
      <div>${issues || '<span style="color:var(--text-muted);font-size:0.86rem;">No sky-quality challenges logged yet.</span>'}</div>
    </div>
  `;
}

document.addEventListener('DOMContentLoaded', () => {
  loadAnalytics().catch(console.error);
  document.getElementById('analytics-apply-btn')?.addEventListener('click', () => loadAnalytics());
  let resizeTimer = null;
  window.addEventListener('resize', () => {
    clearTimeout(resizeTimer);
    resizeTimer = setTimeout(() => renderChartsFromData(cachedAnalyticsData), 180);
  });
});
