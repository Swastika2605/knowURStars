/* Handles night-sky image enhancement, interactive wipe comparison slider, and re-assessment */

import { apiFetch } from './api.js?v=2';
import { escapeHtml } from './main.js?v=6';
import { renderQualityReport } from './image-quality.js?v=3';

export async function runEnhancement(observationId, options) {
  const payload = {
    observation_id: Number(observationId),
    denoise: Boolean(options.denoise),
    background_flatten: Boolean(options.backgroundFlatten),
    clahe_contrast: Boolean(options.claheContrast),
    deconvolve_sharpen: true,
    use_neural_restoration: Boolean(options.useNeural),
  };
  return apiFetch('/api/enhance', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function renderEnhancementComparison(container, data) {
  if (!container || !data) return;

  const ops = (data.operations_applied || [])
    .map((o) => `<span class="badge badge-info">${escapeHtml(o)}</span>`)
    .join(' ');
  const deltaNum = data.quality_after.quality_score - data.quality_before.quality_score;
  const delta = deltaNum.toFixed(1);
  const sign = deltaNum >= 0 ? '+' : '';
  const deltaColor = deltaNum >= 0 ? 'var(--status-good)' : 'var(--status-warn)';

  container.innerHTML = `
    <div style="margin-top:1.15rem;">
      <div style="display:flex;flex-wrap:wrap;justify-content:space-between;align-items:center;gap:0.6rem;margin-bottom:0.85rem;">
        <div style="display:flex;flex-wrap:wrap;gap:0.4rem;">${ops}</div>
        <span class="mono" style="font-size:0.72rem;color:var(--text-muted);">Drag slider below to compare Original vs Enhanced</span>
      </div>

      <div class="grid grid-3" style="margin-bottom:0.9rem;">
        <div class="metric-pill">
          <div class="kpi-label">Quality Delta</div>
          <div class="metric-pill-val" style="color:${deltaColor};">${sign}${delta} pts</div>
          <div style="font-size:0.76rem;color:var(--text-muted);">${data.quality_before.quality_score} → ${data.quality_after.quality_score} / 100</div>
        </div>
        <div class="metric-pill">
          <div class="kpi-label">Mean Centroid Drift</div>
          <div class="metric-pill-val">${data.centroid_drift_px} px</div>
          <div style="font-size:0.76rem;color:var(--text-muted);">Astrometric shift across matched stars</div>
        </div>
        <div class="metric-pill">
          <div class="kpi-label">Artefact Risk Peaks</div>
          <div class="metric-pill-val">${data.artifact_warning_count}</div>
          <div style="font-size:0.76rem;color:var(--text-muted);">New peaks absent in original photo</div>
        </div>
      </div>

      <!-- Interactive Before / After Wipe Slider -->
      <div class="ba-compare-wrap" id="ba-compare-wrap">
        <div class="ba-layer ba-layer-after">
          <img src="${escapeHtml(data.enhanced_image_url)}" alt="Enhanced night-sky photograph" />
        </div>
        <div class="ba-layer ba-layer-before" id="ba-layer-before">
          <img src="${escapeHtml(data.original_image_url)}" alt="Original night-sky photograph" />
        </div>
        <span class="ba-label ba-label-left">Original (${data.quality_before.quality_score}/100)</span>
        <span class="ba-label ba-label-right">Enhanced (${data.quality_after.quality_score}/100)</span>
        <div class="ba-divider" id="ba-divider"></div>
        <div class="ba-handle" id="ba-handle" aria-hidden="true">↔</div>
        <input type="range" min="0" max="100" value="50" class="ba-range-input" id="ba-range-slider" aria-label="Compare original and enhanced photograph" />
      </div>

      <div class="alert alert-warn" style="margin-top:0.9rem;">
        ${escapeHtml(data.scientific_disclaimer)}
      </div>

      <div style="display:flex;justify-content:space-between;align-items:center;flex-wrap:wrap;gap:0.75rem;margin-top:0.95rem;">
        <button type="button" class="details-toggle-btn" id="toggle-enh-metrics-btn">
          Show Detailed Post-Enhancement Metrics ▾
        </button>
        <div style="display:flex;gap:0.7rem;flex-wrap:wrap;">
          <a class="btn btn-primary btn-sm" href="/pages/results.html?id=${data.observation_id}&enhanced=1">
            Identify Using Enhanced Image →
          </a>
          <a class="btn btn-secondary btn-sm" href="/pages/results.html?id=${data.observation_id}">
            Identify Using Original Image
          </a>
        </div>
      </div>

      <div id="enhanced-quality-details" class="hidden" style="margin-top:0.95rem;"></div>
    </div>
  `;
  container.classList.remove('hidden');

  const slider = document.getElementById('ba-range-slider');
  const beforeLayer = document.getElementById('ba-layer-before');
  const divider = document.getElementById('ba-divider');
  const handle = document.getElementById('ba-handle');
  const syncSlider = (pct) => {
    const val = Math.max(0, Math.min(100, Number(pct)));
    if (beforeLayer) beforeLayer.style.clipPath = `inset(0 ${100 - val}% 0 0)`;
    if (divider) divider.style.left = `${val}%`;
    if (handle) handle.style.left = `${val}%`;
  };
  slider?.addEventListener('input', (e) => syncSlider(e.target.value));
  syncSlider(50);

  const toggleBtn = document.getElementById('toggle-enh-metrics-btn');
  const detailsBox = document.getElementById('enhanced-quality-details');
  renderQualityReport(detailsBox, data.quality_after, { compact: true });
  detailsBox?.classList.add('hidden');
  toggleBtn?.addEventListener('click', () => {
    const isHidden = detailsBox.classList.toggle('hidden');
    toggleBtn.textContent = isHidden
      ? 'Show Detailed Post-Enhancement Metrics ▾'
      : 'Hide Detailed Post-Enhancement Metrics ▴';
  });
}
