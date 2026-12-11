const sourceList = document.getElementById('catalogue-source-list');
const errorBox = document.getElementById('provenance-error');

function textNode(tag, className, value) {
  const element = document.createElement(tag);
  if (className) element.className = className;
  element.textContent = value == null ? '' : String(value);
  return element;
}

function formatCount(value) {
  return Number.isSafeInteger(Number(value)) && Number(value) >= 0
    ? Number(value).toLocaleString()
    : '0';
}

function renderCatalogue(catalogue) {
  const card = document.createElement('article');
  card.className = 'source-card';
  card.append(textNode('h3', '', catalogue.name || catalogue.code || 'Catalogue'));
  card.append(textNode('p', 'source-release', `${catalogue.code || '—'} · ${catalogue.release || 'Release not recorded'}${catalogue.reference_epoch ? ` · Epoch ${catalogue.reference_epoch}` : ''}`));

  const stats = document.createElement('div');
  stats.className = 'source-stats';
  const pairs = [
    ['Measurement records', catalogue.measurement_records],
    ['Integrated stars', catalogue.integrated_stars],
    ['Last ingested', catalogue.last_ingested_at ? new Date(catalogue.last_ingested_at).toLocaleString() : 'Not recorded'],
    ['Dataset version', catalogue.dataset_version || 'Not recorded'],
  ];
  for (const [label, value] of pairs) {
    const item = document.createElement('div');
    item.className = 'source-stat';
    item.append(textNode('strong', '', typeof value === 'number' || label.includes('records') || label.includes('stars') ? formatCount(value) : value));
    item.append(textNode('span', '', label));
    stats.append(item);
  }
  card.append(stats);
  card.append(textNode('p', 'source-detail', `Attribution: ${catalogue.attribution || 'Not provided'}`));
  card.append(textNode('p', 'source-detail', `License: ${catalogue.license || 'Not specified'}`));
  sourceList.append(card);
}

async function loadProvenance() {
  try {
    const response = await fetch('/api/provenance', { cache: 'no-store', headers: { Accept: 'application/json' } });
    if (!response.ok) throw new Error(`Request failed (${response.status})`);
    const data = await response.json();
    document.getElementById('provenance-star-count').textContent = formatCount(data.integrated_star_count);
    document.getElementById('provenance-cross-count').textContent = formatCount(data.cross_match_count);

    const pipeline = data.latest_pipeline;
    document.getElementById('provenance-run-status').textContent = pipeline?.status || 'No runs recorded';
    document.getElementById('provenance-run-time').textContent = pipeline
      ? `${pipeline.name || 'Pipeline'} · ${pipeline.layer || 'layer'} · ${pipeline.finished_at ? `finished ${new Date(pipeline.finished_at).toLocaleString()}` : `started ${new Date(pipeline.started_at).toLocaleString()}`}`
      : 'A pipeline run has not been recorded yet.';

    const catalogues = Array.isArray(data.catalogues) ? data.catalogues : [];
    sourceList.replaceChildren();
    if (catalogues.length) catalogues.forEach(renderCatalogue);
    else sourceList.append(textNode('p', 'provenance-muted', 'Catalogue source information is not available.'));

    const quality = data.latest_quality_check;
    document.getElementById('provenance-quality-summary').textContent = quality
      ? `Latest quality check: ${quality.passed ? 'passed' : 'needs review'} · ${quality.catalogue} / ${quality.layer} · ${formatCount(quality.total_records)} checked · ${formatCount(quality.rejected_records)} rejected · ${formatCount(quality.duplicate_records)} duplicates · ${new Date(quality.checked_at).toLocaleString()}`
      : 'No data quality run has been recorded yet.';
    document.getElementById('provenance-updated-at').textContent = data.generated_at
      ? `Summary generated ${new Date(data.generated_at).toLocaleString()}`
      : '';
  } catch {
    errorBox.textContent = 'Catalogue provenance is temporarily unavailable. Please try again later.';
    errorBox.hidden = false;
    sourceList.replaceChildren(textNode('p', 'provenance-muted', 'Source details could not be loaded.'));
    document.getElementById('provenance-quality-summary').textContent = 'Quality summary is unavailable.';
  }
}

loadProvenance();
