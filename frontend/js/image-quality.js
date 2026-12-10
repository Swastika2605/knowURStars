/* Renders accessible optical image quality assessment reports with visual gauges */

import { escapeHtml } from './main.js?v=6';

export function renderQualityReport(container, report, options = {}) {
  if (!container || !report) return;

  const score = Math.max(0, Math.min(100, Number(report.quality_score) || 0));
  const isNotSky = (report.issues || []).includes('not_night_sky');
  const verdictBadge = isNotSky
    ? '<span class="badge badge-poor">Not a Night-Sky Image</span>'
    : report.verdict === 'suitable'
      ? '<span class="badge badge-good">Suitable for Solving</span>'
      : report.verdict === 'marginal'
        ? '<span class="badge badge-warn">Marginal — Enhancement Recommended</span>'
        : '<span class="badge badge-poor">Unsuitable — Retake Required</span>';

  const scoreBarColor =
    report.verdict === 'suitable'
      ? 'linear-gradient(90deg, #10b981, #34d399)'
      : report.verdict === 'marginal'
        ? 'linear-gradient(90deg, #d97706, #fbbf24)'
        : 'linear-gradient(90deg, #dc2626, #f87171)';

  const metricsHtml = (report.metrics || [])
    .map((m) => {
      const cls =
        m.status === 'good'
          ? 'badge-good'
          : m.status === 'warning'
            ? 'badge-warn'
            : 'badge-poor';
      const valStr = Number(m.value).toFixed(m.unit === 'norm' ? 4 : 1);
      return `
        <div class="metric-pill" title="${escapeHtml(m.threshold_basis)}">
          <div class="metric-pill-head">
            <span>${escapeHtml(m.name)}</span>
            <span class="badge ${cls}">${escapeHtml(m.status)}</span>
          </div>
          <div class="metric-pill-val">${valStr} <span style="font-size:0.75rem;color:var(--text-muted);">${escapeHtml(m.unit)}</span></div>
          <div style="font-size:0.73rem;color:var(--text-muted);line-height:1.35;">${escapeHtml(m.threshold_basis)}</div>
        </div>
      `;
    })
    .join('');

  const recsHtml = (report.recommendations || [])
    .map((r) => `<li>${escapeHtml(r)}</li>`)
    .join('');

  const showEnhanceHint = !options.compact && !isNotSky && report.verdict !== 'suitable';
  const enhanceCta = showEnhanceHint
    ? `<div style="margin-top:0.65rem;">
         <button type="button" class="btn btn-secondary btn-sm js-scroll-enhance">
           Enhance Photo to Boost Faint Stars ↓
         </button>
       </div>`
    : '';

  container.innerHTML = `
    <div class="quality-hero-header">
      <div style="flex:1;min-width:190px;">
        <div class="kpi-label">Image Quality Score</div>
        <div style="display:flex;align-items:baseline;gap:0.55rem;">
          <div class="kpi-value">${score.toFixed(1)}</div>
          <span class="mono" style="font-size:0.78rem;color:var(--text-muted);">/ 100</span>
        </div>
        <div class="quality-score-bar">
          <div class="quality-score-fill" style="width:${score.toFixed(1)}%;background:${scoreBarColor};"></div>
        </div>
      </div>
      <div style="text-align:right;">
        ${verdictBadge}
        <div class="mono" style="margin-top:0.4rem;color:var(--text-muted);font-size:0.76rem;">
          ${report.resolution_width} × ${report.resolution_height} px
        </div>
      </div>
    </div>

    <div class="metric-grid">${metricsHtml}</div>

    <div class="alert ${isNotSky ? 'alert-error' : report.verdict === 'suitable' ? 'alert-info' : 'alert-warn'}" style="margin-top:0.95rem;">
      <strong>${isNotSky ? 'Validation Error:' : 'Optical Guidance:'}</strong>
      <ul style="margin:0.35rem 0 0 1.2rem;padding:0;">${recsHtml}</ul>
      ${enhanceCta}
    </div>

    <div style="margin-top:0.55rem;font-size:0.74rem;color:var(--text-muted);">
      Calibration basis: ${escapeHtml(report.calibration_reference)}
    </div>
  `;
  container.classList.remove('hidden');

  if (options.onScrollEnhance) {
    container.querySelector('.js-scroll-enhance')?.addEventListener('click', options.onScrollEnhance);
  }
}
