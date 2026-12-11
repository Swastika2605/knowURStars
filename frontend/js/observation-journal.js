import { apiFetch } from './api.js';

const form = document.getElementById('journal-form');
if (form) {
  const observationId = Number(new URLSearchParams(window.location.search).get('id'));
  const saveButton = document.getElementById('journal-save-btn');
  const statusEl = document.getElementById('journal-status');
  const fields = {
    notes: document.getElementById('journal-notes'),
    location_label: document.getElementById('journal-location-label'),
    latitude_deg: document.getElementById('journal-latitude'),
    longitude_deg: document.getElementById('journal-longitude'),
    equipment: document.getElementById('journal-equipment'),
    focal_length_mm: document.getElementById('journal-focal-length'),
    exposure_seconds: document.getElementById('journal-exposure'),
    iso: document.getElementById('journal-iso'),
  };

  const setStatus = (message, type = '') => {
    statusEl.textContent = message;
    statusEl.classList.remove('error', 'success');
    if (type) statusEl.classList.add(type);
  };
  const optionalNumber = (field) => {
    const value = field.value.trim();
    return value === '' ? null : Number(value);
  };

  if (!Number.isSafeInteger(observationId) || observationId < 1) {
    setStatus('A valid observation is required to save a journal.', 'error');
  } else {
    apiFetch(`/api/history/${observationId}/journal`)
      .then((journal) => {
        fields.notes.value = journal.notes || '';
        fields.location_label.value = journal.location_label || '';
        fields.latitude_deg.value = journal.latitude_deg ?? '';
        fields.longitude_deg.value = journal.longitude_deg ?? '';
        fields.equipment.value = journal.equipment || '';
        fields.focal_length_mm.value = journal.focal_length_mm ?? '';
        fields.exposure_seconds.value = journal.exposure_seconds ?? '';
        fields.iso.value = journal.iso ?? '';
        saveButton.disabled = false;
        setStatus('Journal loaded. These details stay private to this observation.');
      })
      .catch((error) => setStatus(`Could not load this journal: ${error.message}`, 'error'));

    form.addEventListener('submit', async (event) => {
      event.preventDefault();
      saveButton.disabled = true;
      setStatus('Saving…');
      const payload = {
        notes: fields.notes.value,
        location_label: fields.location_label.value,
        latitude_deg: optionalNumber(fields.latitude_deg),
        longitude_deg: optionalNumber(fields.longitude_deg),
        equipment: fields.equipment.value,
        focal_length_mm: optionalNumber(fields.focal_length_mm),
        exposure_seconds: optionalNumber(fields.exposure_seconds),
        iso: optionalNumber(fields.iso),
      };
      try {
        await apiFetch(`/api/history/${observationId}/journal`, {
          method: 'PUT',
          body: JSON.stringify(payload),
        });
        setStatus('Journal saved.', 'success');
      } catch (error) {
        setStatus(`Could not save this journal: ${error.message}`, 'error');
      } finally {
        saveButton.disabled = false;
      }
    });
  }
}
