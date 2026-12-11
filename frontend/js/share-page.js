const token = new URLSearchParams(window.location.search).get('token') || '';
const report = document.getElementById('shared-report');
const errorBox = document.getElementById('share-error');

const showError = (message = 'This report link is unavailable. It may have expired or been revoked.') => {
  errorBox.textContent = message;
  errorBox.hidden = false;
  report.hidden = true;
};

const putText = (id, value) => {
  const element = document.getElementById(id);
  if (element) element.textContent = value == null ? '' : String(value);
};

const finiteNumber = (value) => Number.isFinite(Number(value)) ? Number(value) : null;
const displayNumber = (value, digits = 2) => {
  const n = finiteNumber(value);
  return n === null ? 'Not available' : n.toFixed(digits);
};
const scorePercent = (value) => {
  const n = finiteNumber(value);
  return n === null ? 'Not available' : `${Math.round(Math.max(0, Math.min(1, n)) * 100)}%`;
};
const addCell = (row, value) => {
  const cell = document.createElement('td');
  cell.textContent = value == null || value === '' ? '—' : String(value);
  row.append(cell);
};

function renderMatch(match) {
  const details = document.getElementById('report-match-details');
  const primary = match?.primary_match;
  if (!primary) {
    details.textContent = match?.identified
      ? 'A match was reported, but detailed match evidence is unavailable.'
      : 'No constellation was identified for this observation.';
    return;
  }
  const summary = document.createElement('p');
  const name = String(primary.name || 'Unspecified pattern').slice(0, 80);
  const code = String(primary.iau_code || '').slice(0, 8);
  const count = finiteNumber(primary.matched_star_count);
  const total = finiteNumber(primary.total_pattern_stars);
  summary.textContent = `${name}${code ? ` (${code})` : ''} · ${count ?? '—'} of ${total ?? '—'} reference stars matched · mean residual ${displayNumber(primary.mean_residual_px)} px`;
  details.append(summary);

  const stars = Array.isArray(primary.matched_stars) ? primary.matched_stars.slice(0, 20) : [];
  if (stars.length) {
    const grid = document.createElement('div');
    grid.className = 'share-match-grid';
    for (const star of stars) {
      const card = document.createElement('div');
      card.className = 'share-match-star';
      const starName = String(star?.name || 'Reference star').slice(0, 80);
      card.textContent = `${starName} · RA ${displayNumber(star?.ra_deg, 3)}° · Dec ${displayNumber(star?.dec_deg, 3)}° · residual ${displayNumber(star?.residual_px)} px`;
      grid.append(card);
    }
    details.append(grid);
  }
}

function renderQuality(quality) {
  putText('report-quality-score', quality?.score == null ? 'Not available' : `${displayNumber(quality.score, 1)} / 100`);
  putText('report-quality-verdict', quality?.verdict || 'No quality verdict recorded.');
  const issues = Array.isArray(quality?.issues) ? quality.issues.slice(0, 12) : [];
  const recommendations = Array.isArray(quality?.recommendations) ? quality.recommendations.slice(0, 12) : [];
  const issueBox = document.getElementById('report-quality-issues');
  if (issues.length || recommendations.length) {
    const list = document.createElement('ul');
    list.className = 'quality-issue-list';
    for (const issue of issues) {
      const item = document.createElement('li');
      item.textContent = String(issue).slice(0, 240);
      list.append(item);
    }
    for (const tip of recommendations) {
      const item = document.createElement('li');
      item.textContent = `Recommendation: ${String(tip).slice(0, 240)}`;
      list.append(item);
    }
    issueBox.append(list);
  } else {
    issueBox.textContent = 'No specific quality issues or recommendations were recorded.';
  }

  const tbody = document.getElementById('report-quality-metrics');
  const metrics = Array.isArray(quality?.metrics) ? quality.metrics.slice(0, 20) : [];
  if (!metrics.length) {
    const row = document.createElement('tr');
    const cell = document.createElement('td');
    cell.colSpan = 4;
    cell.className = 'share-table-empty';
    cell.textContent = 'No detailed quality readings are available.';
    row.append(cell);
    tbody.append(row);
    return;
  }
  for (const metric of metrics) {
    const row = document.createElement('tr');
    addCell(row, String(metric?.name || 'Check').slice(0, 80));
    const value = finiteNumber(metric?.value);
    addCell(row, value === null ? 'Not available' : `${value}${metric?.unit ? ` ${String(metric.unit).slice(0, 32)}` : ''}`);
    addCell(row, String(metric?.status || 'Not recorded').slice(0, 24));
    addCell(row, String(metric?.recommendation || '').slice(0, 240));
    tbody.append(row);
  }
}

async function loadReport() {
  if (!/^[A-Za-z0-9_-]{43}$/.test(token)) {
    showError();
    return;
  }
  try {
    const response = await fetch(`/api/share/${encodeURIComponent(token)}`, {
      method: 'GET',
      cache: 'no-store',
      credentials: 'same-origin',
      headers: { Accept: 'application/json' },
    });
    if (!response.ok) throw new Error('unavailable');
    const data = await response.json();
    if (!data || typeof data !== 'object' || Array.isArray(data)) throw new Error('invalid report');

    putText('report-date', data.observed_on || 'Date unavailable');
    const constellation = data.constellation && typeof data.constellation === 'object' ? data.constellation : {};
    const title = constellation.name ? `Observation: ${String(constellation.name).slice(0, 100)}` : 'Sky observation';
    putText('report-title', title);
    putText('report-subtitle', constellation.iau_code ? `Reference designation ${String(constellation.iau_code).slice(0, 8)} · Read-only analysis` : 'Read-only analysis');
    putText('report-star-count', Number.isSafeInteger(data.detected_stars_count) && data.detected_stars_count >= 0 ? data.detected_stars_count.toLocaleString() : 'Not available');
    putText('report-star-confidence', scorePercent(data.confidence?.star_detection));
    putText('report-match-confidence', scorePercent(data.confidence?.constellation_match));
    putText('report-uncertainty', String(data.match?.uncertainty_note || '').slice(0, 400));
    renderMatch(data.match);
    renderQuality(data.quality);

    const image = document.getElementById('shared-image');
    image.src = `/api/share/${encodeURIComponent(token)}/image`;
    image.addEventListener('error', () => {
      image.hidden = true;
      const notice = document.createElement('p');
      notice.className = 'share-muted';
      notice.textContent = 'The shared image is currently unavailable.';
      image.insertAdjacentElement('afterend', notice);
    }, { once: true });
    document.getElementById('print-report-btn').addEventListener('click', () => window.print());
    errorBox.hidden = true;
    report.hidden = false;
  } catch {
    showError();
  }
}

loadReport();
