/* Observation history listing & deletion */

import { apiFetch } from './api.js';
import { escapeHtml } from './main.js';

async function loadHistory() {
  const res = await apiFetch('/api/history');
  const subtitle = document.getElementById('history-subtitle');
  if (!res.authenticated && subtitle) {
    subtitle.textContent = 'Showing guest session observations. Log in to associate observations with your private account.';
  }

  const tbody = document.getElementById('history-tbody');
  const items = res.items || [];
  if (!items.length) {
    tbody.innerHTML = '<tr><td colspan="8" style="color:var(--text-muted);">No observations recorded yet. Upload a night-sky photo to begin.</td></tr>';
    return;
  }

  tbody.innerHTML = items
    .map(
      (o) => `
      <tr>
        <td><img class="history-thumb" src="${escapeHtml(o.image_url)}" alt="${escapeHtml(o.image_filename)}" /></td>
        <td>
          <strong>${escapeHtml(o.image_filename)}</strong><br/>
          <span class="mono" style="color:var(--text-muted);font-size:0.78rem;">${escapeHtml(o.upload_timestamp)}</span>
        </td>
        <td>${o.quality_score != null ? `${o.quality_score} (${escapeHtml(o.quality_verdict || '')})` : '—'}</td>
        <td>${o.detected_stars_count}</td>
        <td>${o.identified_constellation_name ? `<strong>${escapeHtml(o.identified_constellation_name)}</strong> (${escapeHtml(o.identified_constellation_iau)})` : '—'}</td>
        <td>${o.notes ? `<span title="${escapeHtml(o.notes)}">${escapeHtml(o.notes.slice(0, 90))}${o.notes.length > 90 ? '…' : ''}</span>` : '—'}</td>
        <td><span class="badge badge-info">${escapeHtml(o.processing_status)}</span></td>
        <td style="display:flex;gap:0.45rem;">
          <a class="btn btn-secondary btn-sm" href="/pages/results.html?id=${o.observation_id}">Open</a>
          ${res.authenticated ? `<button class="btn btn-danger btn-sm del-obs-btn" data-id="${o.observation_id}" type="button">Delete</button>` : ''}
        </td>
      </tr>
    `
    )
    .join('');

  tbody.querySelectorAll('.del-obs-btn').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const id = btn.dataset.id;
      btn.disabled = true;
      btn.textContent = 'Deleting...';
      try {
        await apiFetch(`/api/history/${id}`, { method: 'DELETE' });
        await loadHistory();
      } catch (err) {
        btn.disabled = false;
        btn.textContent = 'Delete';
        if (subtitle) {
          subtitle.textContent = `Could not delete observation #${id}: ${err.message}`;
          subtitle.style.color = 'var(--status-bad)';
        }
      }
    });
  });
}

document.addEventListener('DOMContentLoaded', () => {
  loadHistory().catch((err) => {
    const tbody = document.getElementById('history-tbody');
    if (tbody) {
      tbody.innerHTML = `<tr><td colspan="8" style="color:var(--status-bad);">Failed to load observations: ${escapeHtml(err.message)}</td></tr>`;
    }
  });
});
