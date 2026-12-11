/* Renders live camera quality metrics, movement alerts, and pause notices */

import { escapeHtml } from './main.js';

export function renderCameraMonitor(container, payload) {
  if (!container || !payload) return;
  const q = payload.quality || {};
  const alerts = q.alerts || [];

  const verdictBadge =
    q.verdict === 'suitable'
      ? '<span class="badge badge-good">Suitable</span>'
      : q.verdict === 'marginal'
        ? '<span class="badge badge-warn">Marginal</span>'
        : '<span class="badge badge-poor">Paused / Poor</span>';

  const alertsHtml = alerts.length
    ? alerts.map((a) => `<div class="alert alert-warn">${escapeHtml(a)}</div>`).join('')
    : '<div class="alert alert-info">Sky conditions stable for star detection.</div>';

  container.innerHTML = `
    <div style="display:flex;justify-content:space-between;align-items:center;margin-bottom:0.75rem;">
      <div>
        <div class="kpi-label">Live Frame Quality</div>
        <div class="kpi-value" style="font-size:1.55rem;">${Number(q.quality_score || 0).toFixed(1)} / 100</div>
      </div>
      <div>${verdictBadge}</div>
    </div>
    <div class="mono" style="font-size:0.8rem;color:var(--text-muted);">
      Motion delta: ${q.motion_delta ?? 0} · Frame: ${payload.frame_width}×${payload.frame_height}
    </div>
    ${payload.identification_paused ? '<div class="alert alert-error" style="margin-top:0.75rem;">Unreliable conditions detected — constellation identification paused until image stabilizes.</div>' : ''}
    <div class="alerts-stack">${alertsHtml}</div>
  `;
}

export function renderLiveIdentification(container, payload) {
  if (!container || !payload) return;
  const starCount = (payload.detected_stars || []).length;
  const starConfPct = Math.round(Number(payload.star_detection_confidence || 0) * 100);
  const matchConfPct = Math.round(Number(payload.constellation_match_confidence || 0) * 100);
  const pm = payload.primary_match;
  const noStars = payload.identification_paused || starCount === 0;

  container.innerHTML = `
    <div style="display:grid;gap:0.55rem;">
      <div><strong>Detected Stars:</strong> ${noStars ? '0 (No stars detected)' : starCount}</div>
      <div><strong>Star Detection Confidence:</strong> ${starConfPct}%</div>
      <div><strong>Constellation Match Confidence:</strong> ${matchConfPct}%</div>
      ${
        noStars
          ? `<div class="alert alert-error" style="margin-top:0.25rem;">${escapeHtml(payload.status_message || 'No stars detected — point camera at a clear dark night sky.')}</div>`
          : pm && payload.identified
            ? `<div class="alert alert-info"><strong>${escapeHtml(pm.name)} (${escapeHtml(pm.iau_code)})</strong><br/>Matched ${pm.matched_star_count}/${pm.total_pattern_stars} stars · Residual ${pm.mean_residual_px} px</div>`
            : `<div class="page-subtitle" style="font-size:0.86rem;">${escapeHtml(payload.status_message || 'No verified constellation pattern in current frame.')}</div>`
      }
    </div>
  `;
}
