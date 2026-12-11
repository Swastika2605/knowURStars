/* Interactive Canvas overlay with collision-free star labels, hover tooltips, and zoom/pan */

import { apiFetch } from './api.js';
import { escapeHtml } from './main.js';

let obsData = null;
let identData = null;
let imgElement = null;

let zoom = 1.0;
let panX = 0;
let panY = 0;
let isDragging = false;
let didDrag = false;
let dragStart = { x: 0, y: 0 };
let selectedStar = null;
let hoveredStar = null;

function showError(msg) {
  const el = document.getElementById('results-error');
  if (!el) return;
  el.textContent = msg;
  el.classList.remove('hidden');
}

function getTransform(canvas) {
  const baseScale = Math.min(canvas.width / imgElement.width, canvas.height / imgElement.height);
  const s = baseScale * zoom;
  const dpr = window.devicePixelRatio || 1;
  const offsetX = (canvas.width - imgElement.width * s) / 2 + panX * dpr;
  const offsetY = (canvas.height - imgElement.height * s) / 2 + panY * dpr;
  return { s, offsetX, offsetY, dpr };
}

function drawOverlay() {
  const canvas = document.getElementById('sky-overlay-canvas');
  if (!canvas || !imgElement) return;
  const ctx = canvas.getContext('2d');
  const rect = canvas.getBoundingClientRect();
  const dpr = window.devicePixelRatio || 1;
  canvas.width = Math.round(rect.width * dpr);
  canvas.height = Math.round(rect.height * dpr);

  ctx.clearRect(0, 0, canvas.width, canvas.height);
  const { s, offsetX, offsetY } = getTransform(canvas);

  ctx.save();
  ctx.translate(offsetX, offsetY);
  ctx.scale(s, s);
  ctx.drawImage(imgElement, 0, 0);

  const showLines = document.getElementById('toggle-lines')?.checked ?? true;
  const showLabels = document.getElementById('toggle-labels')?.checked ?? true;
  const showDetections = document.getElementById('toggle-detections')?.checked ?? true;

  const primary = identData?.identified ? identData?.primary_match : null;
  const patternDetIds = new Set((primary?.matched_stars || []).map((m) => m.detection_id));

  if (showLines && identData?.identified && primary?.overlay_lines?.length) {
    ctx.lineWidth = Math.max(1.5, 2.2 / zoom);
    for (const line of primary.overlay_lines) {
      ctx.save();
      if (line.both_matched === false) {
        ctx.setLineDash([6 / zoom, 5 / zoom]);
        ctx.strokeStyle = 'rgba(56, 189, 248, 0.42)';
      } else {
        ctx.setLineDash([]);
        ctx.strokeStyle = 'rgba(56, 189, 248, 0.88)';
      }
      ctx.beginPath();
      ctx.moveTo(line.from_x, line.from_y);
      ctx.lineTo(line.to_x, line.to_y);
      ctx.stroke();
      ctx.restore();
    }

    if (showLabels) {
      const firstLine = primary.overlay_lines[0];
      ctx.font = `600 ${Math.max(15, 21 / zoom)}px "Cormorant Garamond", Georgia, serif`;
      ctx.fillStyle = '#e8c476';
      ctx.fillText(primary.name, firstLine.from_x, Math.max(20 / zoom, firstLine.from_y - 20 / zoom));
    }
  }

  const stars = obsData?.detected_stars || [];
  if (showDetections) {
    for (const st of stars) {
      const isSelected = selectedStar && selectedStar.detection_id === st.detection_id;
      const isHovered = hoveredStar && hoveredStar.detection_id === st.detection_id;
      const isPattern = patternDetIds.has(st.detection_id);
      const isConfirmed = Boolean(st.confirmed_name || st.confirmed_catalogue_star_id);

      const radius = isSelected || isHovered
        ? 11 / zoom
        : isPattern
          ? 8.5 / zoom
          : isConfirmed
            ? 5.5 / zoom
            : 3.8 / zoom;

      ctx.beginPath();
      ctx.arc(st.x, st.y, radius, 0, Math.PI * 2);
      ctx.strokeStyle = st.is_enhancement_artifact_risk
        ? '#f59e0b'
        : isSelected || isHovered
          ? '#ffffff'
          : isPattern
            ? '#f4c974'
            : isConfirmed
              ? 'rgba(56, 189, 248, 0.72)'
              : 'rgba(148, 163, 184, 0.35)';
      ctx.lineWidth = isPattern || isSelected || isHovered ? 2.1 / zoom : 1.1 / zoom;
      ctx.stroke();
    }
  }

  // Collision-aware label rendering (Pattern stars -> Bright named stars -> Selected/Hovered)
  if (showLabels) {
    const placedBoxes = [];
    const collides = (x, y, w, h) =>
      placedBoxes.some((b) => !(x + w < b.x || x > b.x + b.w || y + h < b.y || y > b.y + b.h));

    const drawLabel = (text, px, py, color, bold = false) => {
      const fontSize = Math.max(10, (bold ? 13 : 11) / zoom);
      ctx.font = `${bold ? 700 : 500} ${fontSize}px "Plus Jakarta Sans", sans-serif`;
      const metrics = ctx.measureText(text);
      const pad = 4 / zoom;
      const lx = px + 9 / zoom;
      const ly = py - fontSize * 0.45;
      const bw = metrics.width + pad * 2;
      const bh = fontSize + pad;

      if (!bold && collides(lx, ly, bw, bh)) return false;

      ctx.fillStyle = 'rgba(2, 4, 12, 0.72)';
      ctx.fillRect(lx - pad * 0.5, ly - pad * 0.2, bw, bh);
      ctx.fillStyle = color;
      ctx.fillText(text, lx + pad * 0.4, ly + fontSize * 0.85);
      placedBoxes.push({ x: lx, y: ly, w: bw, h: bh });
      return true;
    };

    // 1. Always render primary constellation anchor stars first
    for (const st of stars) {
      if (patternDetIds.has(st.detection_id) && st.confirmed_name) {
        drawLabel(st.confirmed_name, st.x, st.y, '#fef08a', true);
      }
    }

    // 2. Render selected or hovered star
    for (const st of [selectedStar, hoveredStar]) {
      if (st) {
        const lbl = st.confirmed_name || `Candidate #${st.detection_id}`;
        drawLabel(lbl, st.x, st.y, '#ffffff', true);
      }
    }

    // 3. Render non-overlapping bright confirmed stars (mag <= 4.6, or more when zoomed in)
    const magCap = zoom >= 1.8 ? 6.5 : 4.6;
    const brightConfirmed = stars
      .filter(
        (st) =>
          st.confirmed_name &&
          !patternDetIds.has(st.detection_id) &&
          !st.confirmed_name.startsWith('Gaia DR3 ') &&
          (st.apparent_mag == null || st.apparent_mag <= magCap)
      )
      .sort((a, b) => (a.apparent_mag ?? 9) - (b.apparent_mag ?? 9));

    for (const st of brightConfirmed) {
      drawLabel(st.confirmed_name, st.x, st.y, '#e2e8f0', false);
    }
  }

  ctx.restore();
}

function renderConfidences() {
  const el = document.getElementById('confidence-bars');
  if (!el || !identData) return;

  const qScore = Number(identData.image_quality_score || 0);
  const starPct = Math.round(Number(identData.star_detection_confidence || 0) * 100);
  const constPct = Math.round(Number(identData.constellation_match_confidence || 0) * 100);

  el.innerHTML = `
    <div>
      <div class="conf-row-head"><span>Image Quality Score</span><strong>${qScore.toFixed(1)} / 100</strong></div>
      <div class="conf-track"><div class="conf-fill" style="width:${Math.min(100, qScore)}%;"></div></div>
    </div>
    <div>
      <div class="conf-row-head"><span>Star Detection Confidence</span><strong>${starPct}%</strong></div>
      <div class="conf-track"><div class="conf-fill" style="width:${starPct}%;"></div></div>
    </div>
    <div>
      <div class="conf-row-head"><span>Constellation Pattern Confidence</span><strong>${constPct}%</strong></div>
      <div class="conf-track"><div class="conf-fill" style="width:${constPct}%;"></div></div>
    </div>
  `;

  const plateBox = document.getElementById('plate-info-box');
  const pm = identData.primary_match;
  const ps = identData.plate_solution;

  if (identData.identified && pm) {
    plateBox.innerHTML = `
      <div class="alert alert-info">
        <strong>Identified: ${escapeHtml(pm.name)} (${escapeHtml(pm.iau_code)})</strong><br/>
        <span>Matched ${pm.matched_star_count}/${pm.total_pattern_stars} pattern stars · Residual: ${pm.mean_residual_px} px</span>
        ${ps ? `<div class="mono" style="margin-top:0.45rem;font-size:0.78rem;">
          FOV ≈ ${ps.fov_width_deg}° · Rot ${ps.rotation_deg}° · Center RA ${ps.image_center_ra_deg}° Dec ${ps.image_center_dec_deg}°
        </div>` : ''}
      </div>
    `;
  } else {
    const emptyMsg = obsData?.detected_stars_count === 0
      ? 'No stars detected. Upload or capture an authentic, clear night-sky photograph with visible stars.'
      : (identData.uncertainty_note || 'No constellation matched.');
    plateBox.innerHTML = `<div class="alert alert-error">${escapeHtml(emptyMsg)}</div>`;
  }
}

function renderStarsTable() {
  const tbody = document.getElementById('detected-stars-tbody');
  if (!tbody || !obsData) return;
  const stars = obsData.detected_stars || [];
  if (!stars.length) {
    tbody.innerHTML = `<tr><td colspan="8" style="text-align:center;color:var(--text-muted);padding:1.25rem;">No verified star detections found — upload an authentic night-sky photograph.</td></tr>`;
    return;
  }
  const sorted = [...stars].sort((a, b) => {
    const ac = a.confirmed_name ? 0 : 1;
    const bc = b.confirmed_name ? 0 : 1;
    if (ac !== bc) return ac - bc;
    return (a.apparent_mag ?? 99) - (b.apparent_mag ?? 99);
  });

  tbody.innerHTML = sorted
    .map(
      (s) => `
      <tr data-det-id="${s.detection_id}" style="cursor:pointer;">
        <td>${s.detection_id}</td>
        <td>${s.confirmed_name ? `<strong>${escapeHtml(s.confirmed_name)}</strong> ${s.constellation_iau ? `<span class="badge badge-gold">${escapeHtml(s.constellation_iau)}</span>` : ''}` : '<span style="color:var(--text-muted);">Unmatched candidate</span>'}</td>
        <td class="mono">(${s.x}, ${s.y})</td>
        <td class="mono">${s.ra_deg != null ? `${s.ra_deg.toFixed(3)}°, ${s.dec_deg.toFixed(3)}°` : 'Unavailable'}</td>
        <td class="mono">${s.snr}</td>
        <td class="mono">${s.fwhm_px} px</td>
        <td class="mono">${s.apparent_mag != null ? `${s.apparent_mag} (cat)` : `${s.estimated_rel_mag} (rel)`}</td>
        <td>${s.is_enhancement_artifact_risk ? '<span class="badge badge-warn">Artefact Risk</span>' : s.confirmed_name ? '<span class="badge badge-good">Catalogue matched</span>' : '<span class="badge badge-warn">Unconfirmed candidate</span>'}</td>
      </tr>
    `
    )
    .join('');

  tbody.querySelectorAll('tr').forEach((tr) => {
    tr.addEventListener('click', () => {
      const id = Number(tr.dataset.detId);
      const st = stars.find((x) => x.detection_id === id);
      if (st) selectStar(st);
    });
  });
}

function selectStar(st) {
  selectedStar = st;
  const body = document.getElementById('selected-star-body');
  if (body) {
    body.innerHTML = `
      <div style="display:grid;gap:0.45rem;">
        <div><strong>${escapeHtml(st.confirmed_name || `Candidate Star #${st.detection_id}`)}</strong></div>
        <div class="mono">Pixel: (${st.x}, ${st.y}) · SNR: ${st.snr} · FWHM: ${st.fwhm_px} px</div>
        <div class="mono">RA/Dec: ${st.ra_deg != null ? `${st.ra_deg}°, ${st.dec_deg}°` : 'Unavailable (no plate link)'}</div>
        <div>HIP ID: ${st.confirmed_hip_id ?? 'Unavailable'} · Gaia DR3: ${escapeHtml(st.confirmed_gaia_source_id || 'Unavailable')}</div>
        <div>Apparent Magnitude: ${st.apparent_mag ?? 'Unavailable (instrumental rel: ' + st.estimated_rel_mag + ')'}</div>
        ${st.confirmed_catalogue_star_id ? `<a class="btn btn-secondary btn-sm" style="margin-top:0.4rem;width:fit-content;" href="/pages/star-explorer.html?star_id=${st.confirmed_catalogue_star_id}">Open Full Catalogue Record</a>` : ''}
      </div>
    `;
  }
  drawOverlay();
}

function findStarAtEvent(canvas, e) {
  if (!imgElement || !obsData?.detected_stars?.length) return null;
  const rect = canvas.getBoundingClientRect();
  const dpr = window.devicePixelRatio || 1;
  const cx = (e.clientX - rect.left) * dpr;
  const cy = (e.clientY - rect.top) * dpr;
  const { s, offsetX, offsetY } = getTransform(canvas);
  const imgX = (cx - offsetX) / s;
  const imgY = (cy - offsetY) / s;

  let closest = null;
  let minDist = 18 / zoom;
  for (const st of obsData.detected_stars) {
    const d = Math.hypot(st.x - imgX, st.y - imgY);
    if (d < minDist) {
      minDist = d;
      closest = st;
    }
  }
  return closest;
}

async function initResults() {
  const params = new URLSearchParams(window.location.search);
  const obsId = params.get('id');
  const useEnhanced = params.get('enhanced') === '1';

  if (!obsId) {
    showError('No observation ID specified.');
    return;
  }

  try {
    identData = await apiFetch(`/api/constellations/identify/${obsId}?use_enhanced=${useEnhanced}`, {
      method: 'POST',
    });
    obsData = await apiFetch(`/api/images/${obsId}`);

    const imgUrl = useEnhanced && obsData.enhanced_image_url ? obsData.enhanced_image_url : obsData.image_url;
    const noStarsDetected = Number(obsData.detected_stars_count || 0) === 0;
    document.getElementById('results-title').textContent = identData.identified && identData.primary_match
      ? `${identData.primary_match.name} (${identData.primary_match.iau_code})`
      : noStarsDetected
        ? 'No Stars Detected'
        : 'No Constellation Matched';
    document.getElementById('results-subtitle').textContent =
      `Observation #${obsId} (${obsData.image_filename}) · ${obsData.detected_stars_count} star-like candidates · ${obsData.detected_stars.filter((s) => s.confirmed_name).length} catalogue-matched stars`;

    if (obsData.enhanced_image_url && !useEnhanced) {
      const btn = document.getElementById('reidentify-enh-btn');
      btn.classList.remove('hidden');
      btn.addEventListener('click', () => {
        window.location.href = `/pages/results.html?id=${obsId}&enhanced=1`;
      });
    }

    imgElement = new Image();
    imgElement.onload = () => drawOverlay();
    imgElement.src = imgUrl;

    if (noStarsDetected) {
      showError('No stars detected in this image. Please upload or capture a clear dark night-sky photograph with visible stars.');
    } else if (!identData.identified && identData.uncertainty_note) {
      showError(identData.uncertainty_note);
    }

    renderConfidences();
    renderStarsTable();
  } catch (err) {
    showError(err.message);
  }
}

document.addEventListener('DOMContentLoaded', () => {
  const canvas = document.getElementById('sky-overlay-canvas');

  document.getElementById('toggle-lines')?.addEventListener('change', drawOverlay);
  document.getElementById('toggle-labels')?.addEventListener('change', drawOverlay);
  document.getElementById('toggle-detections')?.addEventListener('change', drawOverlay);

  document.getElementById('zoom-in-btn')?.addEventListener('click', () => { zoom = Math.min(5, zoom * 1.25); drawOverlay(); });
  document.getElementById('zoom-out-btn')?.addEventListener('click', () => { zoom = Math.max(0.5, zoom / 1.25); drawOverlay(); });
  document.getElementById('zoom-reset-btn')?.addEventListener('click', () => { zoom = 1; panX = 0; panY = 0; drawOverlay(); });

  canvas?.addEventListener('mousedown', (e) => {
    isDragging = true;
    didDrag = false;
    dragStart = { x: e.clientX - panX, y: e.clientY - panY };
  });
  window.addEventListener('mousemove', (e) => {
    if (isDragging) {
      didDrag = true;
      panX = e.clientX - dragStart.x;
      panY = e.clientY - dragStart.y;
      drawOverlay();
    } else if (canvas && e.target === canvas) {
      const hit = findStarAtEvent(canvas, e);
      if (hit !== hoveredStar) {
        hoveredStar = hit;
        drawOverlay();
      }
    }
  });
  window.addEventListener('mouseup', () => { isDragging = false; });

  canvas?.addEventListener('click', (e) => {
    if (didDrag) return;
    const hit = findStarAtEvent(canvas, e);
    if (hit) selectStar(hit);
  });

  window.addEventListener('resize', drawOverlay);
  initResults();
});
