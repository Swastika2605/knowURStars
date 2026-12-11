import { apiFetch } from './api.js';

const timeInput = document.getElementById('planner-time');
const latitudeInput = document.getElementById('planner-latitude');
const longitudeInput = document.getElementById('planner-longitude');
const form = document.getElementById('planner-form');
const calculateButton = document.getElementById('planner-calculate-btn');
const locationButton = document.getElementById('planner-location-btn');
const statusEl = document.getElementById('planner-status');
const resultsEl = document.getElementById('planner-results');
const timeSummaryEl = document.getElementById('planner-time-summary');

function localDateTimeValue(date) {
  const offsetMs = date.getTimezoneOffset() * 60_000;
  return new Date(date.getTime() - offsetMs).toISOString().slice(0, 16);
}

timeInput.value = localDateTimeValue(new Date());

function normalizeDegrees(degrees) {
  return ((degrees % 360) + 360) % 360;
}

function getLocalSiderealDegrees(date, longitudeDeg) {
  const julianDate = date.getTime() / 86_400_000 + 2_440_587.5;
  const centuries = (julianDate - 2_451_545.0) / 36_525;
  const gmst = normalizeDegrees(
    280.46061837
      + 360.98564736629 * (julianDate - 2_451_545.0)
      + 0.000387933 * centuries ** 2
      - centuries ** 3 / 38_710_000,
  );
  return normalizeDegrees(gmst + longitudeDeg);
}

function positionFor(raDeg, decDeg, latitudeDeg, localSiderealDeg) {
  const radians = Math.PI / 180;
  const lat = latitudeDeg * radians;
  const dec = decDeg * radians;
  let hourAngle = normalizeDegrees(localSiderealDeg - raDeg);
  if (hourAngle > 180) hourAngle -= 360;
  const ha = hourAngle * radians;
  const altitudeRad = Math.asin(
    Math.sin(lat) * Math.sin(dec) + Math.cos(lat) * Math.cos(dec) * Math.cos(ha),
  );
  const azimuthRad = Math.atan2(
    -Math.cos(dec) * Math.sin(ha),
    Math.sin(dec) * Math.cos(lat) - Math.cos(dec) * Math.sin(lat) * Math.cos(ha),
  );
  return {
    altitude: altitudeRad / radians,
    azimuth: normalizeDegrees(azimuthRad / radians),
  };
}

function visibilityFor(altitude) {
  if (altitude <= 0) return { label: 'Below horizon', visible: false };
  if (altitude < 10) return { label: 'Near horizon', visible: true };
  if (altitude < 30) return { label: 'Visible', visible: true };
  return { label: 'Well placed', visible: true };
}

function setStatus(message, isError = false) {
  statusEl.textContent = message;
  statusEl.classList.toggle('error', isError);
}

function renderResults(constellations, latitude, longitude, date) {
  const lst = getLocalSiderealDegrees(date, longitude);
  const rows = constellations
    .filter((item) => Number.isFinite(Number(item.center_ra_deg)) && Number.isFinite(Number(item.center_dec_deg)))
    .map((item) => {
      const position = positionFor(Number(item.center_ra_deg), Number(item.center_dec_deg), latitude, lst);
      return { item, ...position, visibility: visibilityFor(position.altitude) };
    })
    .sort((a, b) => b.altitude - a.altitude);

  resultsEl.replaceChildren();
  if (!rows.length) {
    const empty = document.createElement('div');
    empty.className = 'glass-card planner-empty';
    empty.textContent = 'No constellation coordinates are available right now.';
    resultsEl.append(empty);
    return { visibleCount: 0, total: 0 };
  }

  rows.forEach(({ item, altitude, azimuth, visibility }) => {
    const card = document.createElement('article');
    card.className = `glass-card planner-card${visibility.visible ? '' : ' planner-card-below'}`;

    const top = document.createElement('div');
    top.className = 'planner-card-top';
    const nameWrap = document.createElement('div');
    const name = document.createElement('h3');
    name.className = 'planner-constellation-name';
    name.textContent = item.name;
    const code = document.createElement('span');
    code.className = 'planner-code';
    code.textContent = `${item.iau_code || '—'} · ${item.english_meaning || 'Constellation'}`;
    nameWrap.append(name, code);
    const badge = document.createElement('span');
    badge.className = `badge ${visibility.visible ? 'badge-gold' : ''}`;
    badge.textContent = visibility.label;
    top.append(nameWrap, badge);

    const coords = document.createElement('div');
    coords.className = 'planner-coordinates';
    const altText = document.createElement('span');
    altText.textContent = `Altitude ${altitude.toFixed(1)}°`;
    const azText = document.createElement('span');
    azText.textContent = `Azimuth ${azimuth.toFixed(1)}°`;
    coords.append(altText, azText);

    const track = document.createElement('div');
    track.className = 'planner-altitude-track';
    track.setAttribute('aria-label', `Altitude ${altitude.toFixed(1)} degrees above the horizon`);
    track.setAttribute('role', 'img');
    const fill = document.createElement('div');
    fill.className = 'planner-altitude-fill';
    fill.style.width = `${Math.max(0, Math.min(100, (altitude / 90) * 100))}%`;
    track.append(fill);
    card.append(top, coords, track);
    resultsEl.append(card);
  });

  const visibleCount = rows.filter((row) => row.visibility.visible).length;
  return { visibleCount, total: rows.length };
}

async function calculateVisibility(event) {
  event?.preventDefault();
  statusEl.classList.remove('error');

  const date = new Date(timeInput.value);
  const latitude = Number(latitudeInput.value);
  const longitude = Number(longitudeInput.value);
  if (!timeInput.value || Number.isNaN(date.getTime())) {
    setStatus('Choose a valid local date and time.', true);
    timeInput.focus();
    return;
  }
  if (!Number.isFinite(latitude) || latitude < -90 || latitude > 90) {
    setStatus('Latitude must be between −90° and 90°.', true);
    latitudeInput.focus();
    return;
  }
  if (!Number.isFinite(longitude) || longitude < -180 || longitude > 180) {
    setStatus('Longitude must be between −180° and 180°.', true);
    longitudeInput.focus();
    return;
  }

  calculateButton.disabled = true;
  setStatus('Calculating positions in your browser…');
  try {
    const response = await apiFetch('/api/constellations');
    const constellations = Array.isArray(response.constellations) ? response.constellations : [];
    const summary = renderResults(constellations, latitude, longitude, date);
    const localTime = new Intl.DateTimeFormat(undefined, {
      dateStyle: 'medium', timeStyle: 'short',
    }).format(date);
    timeSummaryEl.textContent = `${summary.visibleCount} of ${summary.total} above · ${localTime}`;
    setStatus('Positions calculated in this browser. Use altitude and azimuth as a guide to where each constellation appears.');
  } catch (error) {
    setStatus(`Could not load the constellation reference data: ${error.message}`, true);
  } finally {
    calculateButton.disabled = false;
  }
}

form.addEventListener('submit', calculateVisibility);
locationButton.addEventListener('click', () => {
  if (!navigator.geolocation) {
    setStatus('This browser does not provide location access. Enter coordinates manually.', true);
    return;
  }
  locationButton.disabled = true;
  setStatus('Waiting for your location permission…');
  navigator.geolocation.getCurrentPosition(
    ({ coords }) => {
      latitudeInput.value = coords.latitude.toFixed(5);
      longitudeInput.value = coords.longitude.toFixed(5);
      locationButton.disabled = false;
      setStatus('Location filled in. Coordinates remain in this browser until you leave the page.');
      latitudeInput.focus();
    },
    (error) => {
      const message = error.code === error.PERMISSION_DENIED
        ? 'Location permission was denied. You can enter coordinates manually.'
        : 'Could not get your location. Enter coordinates manually or try again.';
      locationButton.disabled = false;
      setStatus(message, true);
    },
    { enableHighAccuracy: false, maximumAge: 300_000, timeout: 10_000 },
  );
});
