/* Individual Star Explorer powered by /api/explorer/stars */

import { apiFetch } from './api.js';
import { escapeHtml } from './main.js';

let currentPage = 1;
const pageSize = 20;
let totalItems = 0;

function fmt(val, suffix = '') {
  return val === null || val === undefined || val === ''
    ? '<span style="color:var(--text-muted);">Unavailable</span>'
    : `${escapeHtml(val)}${suffix}`;
}

function spectralBadge(spClass, spType) {
  if (!spType) return '<span style="color:var(--text-muted);">Unavailable</span>';
  const c = (spClass || '').toUpperCase();
  const cls = ['O', 'B', 'A', 'F', 'G', 'K', 'M'].includes(c) ? `spec-${c}` : 'spec-unknown';
  return `<span class="spectral-badge ${cls}">${escapeHtml(c || '?')}</span> <span class="mono">${escapeHtml(spType)}</span>`;
}

async function loadStars() {
  const search = document.getElementById('star-search')?.value.trim() || '';
  const cat = document.getElementById('star-cat')?.value || '';
  const spec = document.getElementById('star-spec')?.value || '';
  const mag = document.getElementById('star-mag')?.value || '';

  const qs = new URLSearchParams({ page: String(currentPage), page_size: String(pageSize) });
  if (search) qs.set('search', search);
  if (cat) qs.set('catalogue', cat);
  if (spec) qs.set('spectral_class', spec);
  if (mag) qs.set('max_mag', mag);

  const data = await apiFetch(`/api/explorer/stars?${qs.toString()}`);
  totalItems = data.total || 0;
  document.getElementById('stars-total-badge').textContent = `${totalItems.toLocaleString()} stars`;
  document.getElementById('page-indicator').textContent = `Page ${currentPage} of ${Math.max(1, Math.ceil(totalItems / pageSize))}`;
  document.getElementById('prev-page-btn').disabled = currentPage <= 1;
  document.getElementById('next-page-btn').disabled = currentPage * pageSize >= totalItems;

  const tbody = document.getElementById('stars-table-body');
  tbody.innerHTML = (data.items || [])
    .map(
      (s) => `
      <tr data-star-id="${s.star_id}" style="cursor:pointer;">
        <td><strong>${escapeHtml(s.canonical_name || s.primary_source_id)}</strong></td>
        <td><span class="badge badge-info">${escapeHtml(s.primary_catalogue)}</span></td>
        <td class="mono">${Number(s.ra_deg).toFixed(3)}°, ${Number(s.dec_deg).toFixed(3)}°</td>
        <td class="mono">${s.apparent_mag != null ? Number(s.apparent_mag).toFixed(2) : '—'}</td>
        <td class="mono">${s.distance_ly != null ? Number(s.distance_ly).toFixed(1) : '—'}</td>
        <td>${spectralBadge(s.spectral_class, s.spectral_type)}</td>
      </tr>
    `
    )
    .join('');

  tbody.querySelectorAll('tr').forEach((tr) => {
    tr.addEventListener('click', () => loadStarDetail(Number(tr.dataset.starId)));
  });
}

async function loadStarDetail(starId) {
  const el = document.getElementById('star-detail-content');
  el.innerHTML = '<div class="spinner"></div> Loading star provenance...';
  try {
    const s = await apiFetch(`/api/explorer/stars/${starId}`);
    const crossHtml = (s.cross_matches || []).length
      ? s.cross_matches
          .map(
            (c) => `
          <div class="alert alert-info" style="font-size:0.8rem;margin-top:0.5rem;">
            <strong>${escapeHtml(c.catalogue_a)}</strong> (${escapeHtml(c.identifier_a)}) ↔
            <strong>${escapeHtml(c.catalogue_b)}</strong> (${escapeHtml(c.identifier_b)})<br/>
            Separation: ${c.angular_separation_arcsec}" · Grade: <strong>${escapeHtml(c.match_quality_grade)}</strong> (score ${c.match_score})
          </div>
        `
          )
          .join('')
      : '<div style="font-size:0.82rem;color:var(--text-muted);margin-top:0.4rem;">No cross-catalogue links recorded.</div>';

    el.innerHTML = `
      <h3 style="margin:0 0 0.4rem;">${escapeHtml(s.canonical_name || s.primary_source_id)}</h3>
      <div style="display:flex;flex-wrap:wrap;gap:0.4rem;margin-bottom:0.9rem;">
        <span class="badge badge-info">${escapeHtml(s.primary_catalogue)}</span>
        ${s.constellation_iau ? `<span class="badge badge-gold">${escapeHtml(s.constellation_iau)}</span>` : ''}
      </div>
      <div style="display:grid;gap:0.48rem;font-size:0.86rem;">
        <div><strong>Gaia DR3 ID:</strong> <span class="mono">${fmt(s.gaia_source_id)}</span></div>
        <div><strong>Hipparcos ID:</strong> <span class="mono">${fmt(s.hip_id)}</span></div>
        <div><strong>SIMBAD ID:</strong> <span class="mono">${fmt(s.simbad_main_id)}</span></div>
        <div><strong>ICRS J2000:</strong> <span class="mono">${s.ra_deg.toFixed(6)}°, ${s.dec_deg.toFixed(6)}°</span></div>
        <div><strong>Apparent Mag (${escapeHtml(s.mag_band || '—')}):</strong> <span class="mono">${fmt(s.apparent_mag)}</span></div>
        <div><strong>Absolute Mag:</strong> <span class="mono">${fmt(s.absolute_mag)}</span></div>
        <div><strong>Parallax:</strong> <span class="mono">${s.parallax_mas != null ? `${s.parallax_mas} ± ${s.parallax_error_mas ?? '?'} mas` : fmt(null)}</span></div>
        <div><strong>Distance:</strong> <span class="mono">${s.distance_pc != null ? `${s.distance_pc} pc (${s.distance_ly} ly)` : fmt(null)}</span></div>
        <div><strong>Proper Motion:</strong> <span class="mono">${s.pmra_mas_yr != null ? `μα*=${s.pmra_mas_yr}, μδ=${s.pmdec_mas_yr} mas/yr` : fmt(null)}</span></div>
        <div><strong>Spectral Type:</strong> ${spectralBadge(s.spectral_class, s.spectral_type)}</div>
        <div><strong>Effective Temp:</strong> <span class="mono">${s.teff_k != null ? `${Math.round(s.teff_k)} K` : fmt(null)}</span></div>
      </div>
      <h4 style="margin:1.15rem 0 0.25rem;">Cross-Match Provenance</h4>
      ${crossHtml}
    `;
  } catch (err) {
    el.innerHTML = `<div class="alert alert-error">${escapeHtml(err.message)}</div>`;
  }
}

document.addEventListener('DOMContentLoaded', () => {
  const params = new URLSearchParams(window.location.search);
  const initialSearch = params.get('search');
  if (initialSearch) {
    const searchInput = document.getElementById('star-search');
    if (searchInput) searchInput.value = initialSearch;
  }
  loadStars().catch(console.error);
  const initialStar = params.get('star_id');
  if (initialStar) loadStarDetail(Number(initialStar));

  document.getElementById('star-filter-btn')?.addEventListener('click', () => {
    currentPage = 1;
    loadStars();
  });
  document.getElementById('star-search')?.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') {
      currentPage = 1;
      loadStars();
    }
  });
  document.getElementById('prev-page-btn')?.addEventListener('click', () => {
    if (currentPage > 1) {
      currentPage -= 1;
      loadStars();
    }
  });
  document.getElementById('next-page-btn')?.addEventListener('click', () => {
    if (currentPage * pageSize < totalItems) {
      currentPage += 1;
      loadStars();
    }
  });
});
