/* Streamlined night-sky photograph upload, auto-assessment, enhancement, and paste/drop UX */

import { uploadWithProgress } from './api.js?v=2';
import { renderQualityReport } from './image-quality.js?v=3';
import { renderEnhancementComparison, runEnhancement } from './enhancement.js?v=3';

const ALLOWED_TYPES = new Set(['image/jpeg', 'image/png', 'image/webp']);
const MAX_BYTES = 20 * 1024 * 1024;

let selectedFile = null;
let previewObjectUrl = null;
let currentObservationId = null;
let useEnhancedForIdentify = false;
let isUploading = false;

function showError(msg) {
  const el = document.getElementById('upload-error');
  if (!el) return;
  if (!msg) {
    el.classList.add('hidden');
    el.textContent = '';
  } else {
    el.textContent = msg;
    el.classList.remove('hidden');
  }
}

function formatFileSize(bytes) {
  if (!bytes) return '0 B';
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function setStepperState(stage) {
  // stage: 1 = select frame, 2 = quality assessed, 3 = enhanced / solving
  const s1 = document.getElementById('step-1-pill');
  const s2 = document.getElementById('step-2-pill');
  const s3 = document.getElementById('step-3-pill');
  const n1 = document.getElementById('step-1-num');
  const n2 = document.getElementById('step-2-num');
  const n3 = document.getElementById('step-3-num');
  if (!s1 || !s2 || !s3) return;

  [s1, s2, s3].forEach((el) => el.classList.remove('active', 'done'));
  if (n1) n1.textContent = '1';
  if (n2) n2.textContent = '2';
  if (n3) n3.textContent = '3';

  if (stage === 1) {
    s1.classList.add('active');
  } else if (stage === 2) {
    s1.classList.add('done');
    if (n1) n1.textContent = '✓';
    s2.classList.add('active');
  } else if (stage === 3) {
    s1.classList.add('done');
    s2.classList.add('done');
    if (n1) n1.textContent = '✓';
    if (n2) n2.textContent = '✓';
    s3.classList.add('active');
  }
}

function resetWorkflow() {
  selectedFile = null;
  currentObservationId = null;
  useEnhancedForIdentify = false;
  showError(null);

  if (previewObjectUrl) {
    URL.revokeObjectURL(previewObjectUrl);
    previewObjectUrl = null;
  }

  document.getElementById('drop-zone')?.classList.remove('hidden');
  document.getElementById('preview-section')?.classList.add('hidden');
  document.getElementById('progress-wrap')?.classList.add('hidden');
  document.getElementById('identify-action-bar')?.classList.add('hidden');
  document.getElementById('frame-status-badge')?.classList.add('hidden');
  document.getElementById('enhancement-section')?.classList.add('hidden');
  document.getElementById('enhancement-result')?.classList.add('hidden');
  document.getElementById('quality-report-panel')?.classList.add('hidden');
  document.getElementById('quality-placeholder')?.classList.remove('hidden');

  const fileInput = document.getElementById('file-input');
  if (fileInput) fileInput.value = '';
  setStepperState(1);
}

function scrollToEnhancement() {
  const sec = document.getElementById('enhancement-section');
  if (!sec) return;
  sec.classList.remove('hidden');
  sec.scrollIntoView({ behavior: 'smooth', block: 'start' });
}

async function handleFileSelect(file) {
  showError(null);
  if (!file || isUploading) return;

  // Accept clipboard pastes where filename may be generic
  const mime = file.type || '';
  if (!ALLOWED_TYPES.has(mime)) {
    showError('Unsupported image format. Please choose a JPG, JPEG, PNG, or WebP photograph.');
    return;
  }
  if (file.size > MAX_BYTES) {
    showError('File exceeds the 20 MB limit.');
    return;
  }

  selectedFile = file;
  currentObservationId = null;
  useEnhancedForIdentify = false;

  // Reset right-hand quality & downstream enhancement state cleanly for the new photo
  document.getElementById('enhancement-section')?.classList.add('hidden');
  document.getElementById('enhancement-result')?.classList.add('hidden');
  document.getElementById('identify-action-bar')?.classList.add('hidden');
  document.getElementById('quality-report-panel')?.classList.add('hidden');
  document.getElementById('quality-placeholder')?.classList.remove('hidden');

  if (previewObjectUrl) URL.revokeObjectURL(previewObjectUrl);
  previewObjectUrl = URL.createObjectURL(file);

  const previewImg = document.getElementById('preview-img');
  if (previewImg) previewImg.src = previewObjectUrl;

  const metaName = document.getElementById('file-meta-name');
  const metaDims = document.getElementById('file-meta-dims');
  if (metaName) metaName.textContent = file.name || 'Pasted night-sky frame';
  if (metaDims) metaDims.textContent = formatFileSize(file.size);

  // Swap bulky drop-zone out for the compact preview frame above the fold
  document.getElementById('drop-zone')?.classList.add('hidden');
  document.getElementById('preview-section')?.classList.remove('hidden');

  // Reset file input so selecting the same filename later still triggers change
  const fileInput = document.getElementById('file-input');
  if (fileInput) fileInput.value = '';

  // Automatically start upload & optical quality assessment without extra user friction
  await runAutoUploadAndAssess();
}

async function runAutoUploadAndAssess() {
  if (!selectedFile) return;
  isUploading = true;
  showError(null);

  const scanOverlay = document.getElementById('preview-scan-overlay');
  const scanText = document.getElementById('scan-status-text');
  const progWrap = document.getElementById('progress-wrap');
  const progFill = document.getElementById('progress-fill');
  const progLabel = document.getElementById('progress-label');
  const statusBadge = document.getElementById('frame-status-badge');

  scanOverlay?.classList.remove('hidden');
  progWrap?.classList.remove('hidden');
  if (progFill) progFill.style.width = '10%';
  if (progLabel) progLabel.textContent = 'Uploading frame...';
  if (scanText) scanText.textContent = 'Uploading & assessing optical quality...';
  if (statusBadge) {
    statusBadge.textContent = 'Assessing...';
    statusBadge.className = 'badge badge-info';
  }

  const formData = new FormData();
  formData.append('file', selectedFile);

  try {
    const res = await uploadWithProgress('/api/images/upload', formData, (pct) => {
      if (progFill) progFill.style.width = `${pct}%`;
      if (progLabel) {
        progLabel.textContent =
          pct < 100
            ? `Uploading (${pct}%)...`
            : 'Running optical PSF, noise floor & star visibility assessment...';
      }
    });

    currentObservationId = res.observation_id;
    const metaDims = document.getElementById('file-meta-dims');
    if (metaDims) {
      metaDims.textContent = `${res.width}×${res.height} · ${formatFileSize(selectedFile.size)}`;
    }
    if (progLabel) {
      progLabel.textContent = `Observation #${currentObservationId} saved (${res.width}×${res.height})`;
    }
    if (statusBadge) {
      statusBadge.textContent = `Obs #${currentObservationId}`;
      statusBadge.className = 'badge badge-good';
    }

    document.getElementById('quality-placeholder')?.classList.add('hidden');
    renderQualityReport(document.getElementById('quality-report-panel'), res.quality_report, {
      onScrollEnhance: scrollToEnhancement,
    });

    const issues = res.quality_report?.issues || [];
    const isNotSky = issues.includes('not_night_sky');
    if (isNotSky) {
      showError(
        'No stars detected — not a valid night-sky photograph. Plate solving is blocked for non-sky, bright, indoor, text, or cluttered scenes. Click "Change Photo" to upload a clear night-sky photograph.'
      );
      if (statusBadge) {
        statusBadge.textContent = 'No Stars / Not Sky';
        statusBadge.className = 'badge badge-poor';
      }
      document.getElementById('identify-action-bar')?.classList.add('hidden');
      document.getElementById('enhancement-section')?.classList.add('hidden');
      setStepperState(2);
      return;
    }

    const starMetric = (res.quality_report?.metrics || []).find((m) => m.name === 'Visible Star Peaks');
    const starPeaksCount = Number(starMetric?.value ?? 0);
    if (starPeaksCount < 3) {
      showError(
        'No usable stars detected in this photograph (< 3 isolated star peaks). If this is a real dim night sky, enhance it below first; otherwise upload a clearer night-sky photograph.'
      );
    }

    const targetHint = document.getElementById('identify-target-hint');
    if (targetHint) {
      targetHint.textContent = 'Original frame ready · matches stars against Gaia DR3 & Hipparcos';
    }
    const identifyBtn = document.getElementById('identify-btn');
    if (identifyBtn) {
      identifyBtn.disabled = false;
      identifyBtn.textContent = 'Detect Stars & Identify Constellation →';
    }

    document.getElementById('identify-action-bar')?.classList.remove('hidden');
    document.getElementById('enhancement-section')?.classList.remove('hidden');
    setStepperState(2);
  } catch (err) {
    showError(err.message);
    if (statusBadge) {
      statusBadge.textContent = 'Upload Error';
      statusBadge.className = 'badge badge-poor';
    }
  } finally {
    isUploading = false;
    scanOverlay?.classList.add('hidden');
  }
}

async function handleEnhance() {
  if (!currentObservationId) return;
  const btn = document.getElementById('enhance-btn');
  btn.disabled = true;
  btn.textContent = 'Enhancing...';
  showError(null);
  try {
    const data = await runEnhancement(currentObservationId, {
      denoise: document.getElementById('opt-denoise').checked,
      backgroundFlatten: document.getElementById('opt-bg').checked,
      claheContrast: document.getElementById('opt-clahe').checked,
      useNeural: document.getElementById('opt-neural').checked,
    });
    useEnhancedForIdentify = true;
    renderEnhancementComparison(document.getElementById('enhancement-result'), data);
    setStepperState(3);

    const identifyBtn = document.getElementById('identify-btn');
    const targetHint = document.getElementById('identify-target-hint');
    if (identifyBtn) identifyBtn.textContent = 'Identify Using Enhanced Image →';
    if (targetHint) targetHint.textContent = 'Enhanced version ready (original preserved untouched)';
  } catch (err) {
    showError(err.message);
  } finally {
    btn.disabled = false;
    btn.textContent = 'Enhance & Re-Assess';
  }
}

document.addEventListener('DOMContentLoaded', () => {
  const dropZone = document.getElementById('drop-zone');
  const fileInput = document.getElementById('file-input');
  const browseBtn = document.getElementById('browse-btn');
  const changePhotoBtn = document.getElementById('change-photo-btn');
  const clearPhotoBtn = document.getElementById('clear-photo-btn');
  const jumpEnhanceBtn = document.getElementById('jump-enhance-btn');
  const identifyBtn = document.getElementById('identify-btn');
  const enhanceBtn = document.getElementById('enhance-btn');

  browseBtn?.addEventListener('click', (e) => {
    e.stopPropagation();
    fileInput.click();
  });
  dropZone?.addEventListener('click', () => fileInput.click());
  dropZone?.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      fileInput.click();
    }
  });
  changePhotoBtn?.addEventListener('click', () => fileInput.click());
  clearPhotoBtn?.addEventListener('click', resetWorkflow);
  jumpEnhanceBtn?.addEventListener('click', scrollToEnhancement);

  fileInput?.addEventListener('change', (e) => handleFileSelect(e.target.files?.[0]));

  // Prevent browser accidentally navigating away when user drops slightly outside drop-zone
  window.addEventListener('dragover', (e) => e.preventDefault());
  window.addEventListener('drop', (e) => {
    e.preventDefault();
    const dropped = e.dataTransfer?.files?.[0];
    if (dropped) handleFileSelect(dropped);
  });

  dropZone?.addEventListener('dragover', (e) => {
    e.preventDefault();
    dropZone.classList.add('dragover');
  });
  dropZone?.addEventListener('dragleave', () => dropZone.classList.remove('dragover'));
  dropZone?.addEventListener('drop', (e) => {
    e.preventDefault();
    e.stopPropagation();
    dropZone.classList.remove('dragover');
    handleFileSelect(e.dataTransfer?.files?.[0]);
  });

  // Support Ctrl+V / Cmd+V clipboard screenshot pasting
  window.addEventListener('paste', (e) => {
    const items = e.clipboardData?.items || [];
    for (const item of items) {
      if (item.type && item.type.startsWith('image/')) {
        const blob = item.getAsFile();
        if (blob) {
          e.preventDefault();
          handleFileSelect(blob);
          return;
        }
      }
    }
  });

  enhanceBtn?.addEventListener('click', handleEnhance);
  identifyBtn?.addEventListener('click', () => {
    if (!currentObservationId) return;
    identifyBtn.disabled = true;
    identifyBtn.textContent = 'Running Plate Solver...';
    const enhParam = useEnhancedForIdentify ? '&enhanced=1' : '';
    window.location.href = `/pages/results.html?id=${currentObservationId}${enhParam}`;
  });
});
