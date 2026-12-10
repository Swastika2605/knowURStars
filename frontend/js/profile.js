/* Observer Profile controller with celestial avatar customization & birthday auto-age */

import { apiFetch, getAuthToken, setAuthSession } from './api.js';
import { AVATAR_OPTIONS, getAvatarSvg, renderAvatarBadgeHtml } from './avatars.js';
import { initNavigation } from './main.js';

let currentUser = null;
let selectedAvatarId = 'initial';

function showStatus(msg, isError = false) {
  const el = document.getElementById('profile-status');
  if (!el) return;
  el.textContent = msg;
  el.className = `alert ${isError ? 'alert-error' : 'alert-info'}`;
  el.classList.remove('hidden');
}

function calcAgeFromDateStr(dateStr) {
  if (!dateStr) return null;
  const parts = dateStr.split('-').map(Number);
  if (parts.length !== 3 || parts.some(Number.isNaN)) return null;
  const [by, bm, bd] = parts;
  const now = new Date();
  let age = now.getFullYear() - by;
  const curMonth = now.getMonth() + 1;
  const curDay = now.getDate();
  if (curMonth < bm || (curMonth === bm && curDay < bd)) {
    age -= 1;
  }
  return age >= 0 ? age : null;
}

function isBirthdayToday(dateStr) {
  if (!dateStr) return false;
  const parts = dateStr.split('-').map(Number);
  if (parts.length !== 3) return false;
  const now = new Date();
  return parts[1] === now.getMonth() + 1 && parts[2] === now.getDate();
}

function syncAgeInputWithBirthday() {
  const bdayInput = document.getElementById('edit-birthday');
  const ageInput = document.getElementById('edit-age');
  const hint = document.getElementById('age-auto-hint');
  if (!bdayInput || !ageInput) return;

  if (bdayInput.value) {
    const computed = calcAgeFromDateStr(bdayInput.value);
    if (computed !== null) ageInput.value = String(computed);
    ageInput.readOnly = true;
    hint?.classList.remove('hidden');
  } else {
    ageInput.readOnly = false;
    hint?.classList.add('hidden');
  }
}

function renderAvatarPicker(user) {
  const grid = document.getElementById('avatar-picker-grid');
  if (!grid) return;

  grid.innerHTML = AVATAR_OPTIONS.map((opt) => {
    const active = opt.id === selectedAvatarId;
    return `
      <button type="button" class="avatar-choice-btn ${active ? 'active' : ''}" data-avatar-id="${opt.id}" role="radio" aria-checked="${active}">
        ${renderAvatarBadgeHtml({ ...user, avatar_id: opt.id }, 36)}
        <span>${opt.label}</span>
      </button>
    `;
  }).join('');

  grid.querySelectorAll('.avatar-choice-btn').forEach((btn) => {
    btn.addEventListener('click', async () => {
      const chosen = btn.dataset.avatarId;
      selectedAvatarId = chosen;
      document.getElementById('profile-avatar-slot').innerHTML = getAvatarSvg(chosen, currentUser);
      renderAvatarPicker(currentUser);

      // Persist chosen avatar immediately so header badge updates everywhere
      try {
        const updated = await apiFetch('/api/auth/me', {
          method: 'PUT',
          body: JSON.stringify({ avatar_id: chosen }),
        });
        currentUser = updated;
        setAuthSession(getAuthToken(), updated);
        initNavigation();
        showStatus('Observer avatar updated.');
      } catch (err) {
        showStatus(err.message, true);
      }
    });
  });
}

function renderProfile(user) {
  currentUser = user;
  selectedAvatarId = user.avatar_id || 'initial';

  const nameText = user.full_name || 'Not set';
  const bdayText = user.birthday || 'Not set';
  const ageText = user.age != null ? `${user.age} years` : 'Not set';

  const avatarSlot = document.getElementById('profile-avatar-slot');
  if (avatarSlot) {
    avatarSlot.innerHTML = getAvatarSvg(selectedAvatarId, user);
  }
  document.getElementById('profile-display-name').textContent = user.full_name || user.username;
  document.getElementById('profile-display-handle').textContent = `@${user.username}`;

  const bdayBadge = document.getElementById('birthday-today-badge');
  if (bdayBadge) {
    bdayBadge.classList.toggle('hidden', !isBirthdayToday(user.birthday));
  }

  document.getElementById('pf-name').textContent = nameText;
  document.getElementById('pf-username').textContent = user.username;
  document.getElementById('pf-email').textContent = user.email;
  document.getElementById('pf-birthday').textContent = bdayText;
  document.getElementById('pf-age').textContent = ageText;
  document.getElementById('pf-password').textContent = user.masked_password || '********';
  document.getElementById('pf-created').textContent = String(user.created_at).slice(0, 10);

  document.getElementById('edit-fullname').value = user.full_name || '';
  document.getElementById('edit-email').value = user.email || '';
  document.getElementById('edit-birthday').value = user.birthday || '';
  document.getElementById('edit-age').value = user.age != null ? String(user.age) : '';
  syncAgeInputWithBirthday();
  renderAvatarPicker(user);
}

async function initProfile() {
  const token = getAuthToken();
  if (!token) {
    document.getElementById('profile-auth-warning')?.classList.remove('hidden');
    return;
  }

  try {
    const user = await apiFetch('/api/auth/me');
    setAuthSession(token, user);
    renderProfile(user);
    initNavigation();
    document.getElementById('profile-content')?.classList.remove('hidden');
  } catch {
    document.getElementById('profile-auth-warning')?.classList.remove('hidden');
  }
}

document.addEventListener('DOMContentLoaded', () => {
  initProfile();

  const bdayInput = document.getElementById('edit-birthday');
  if (bdayInput) {
    bdayInput.max = new Date().toISOString().slice(0, 10);
    bdayInput.addEventListener('input', syncAgeInputWithBirthday);
    bdayInput.addEventListener('change', syncAgeInputWithBirthday);
  }

  const form = document.getElementById('profile-edit-form');
  form?.addEventListener('submit', async (e) => {
    e.preventDefault();
    const btn = document.getElementById('save-profile-btn');
    btn.disabled = true;

    const bdayVal = document.getElementById('edit-birthday').value.trim();
    const ageRaw = document.getElementById('edit-age').value.trim();
    const curPw = document.getElementById('edit-cur-pw').value;
    const newPw = document.getElementById('edit-new-pw').value;

    const payload = {
      full_name: document.getElementById('edit-fullname').value.trim() || null,
      email: document.getElementById('edit-email').value.trim(),
      birthday: bdayVal || null,
      age: bdayVal ? calcAgeFromDateStr(bdayVal) : (ageRaw ? Number(ageRaw) : null),
      avatar_id: selectedAvatarId,
    };
    if (newPw) {
      payload.current_password = curPw;
      payload.new_password = newPw;
    }

    try {
      const updated = await apiFetch('/api/auth/me', {
        method: 'PUT',
        body: JSON.stringify(payload),
      });
      setAuthSession(getAuthToken(), updated);
      renderProfile(updated);
      initNavigation();
      document.getElementById('edit-cur-pw').value = '';
      document.getElementById('edit-new-pw').value = '';
      showStatus('Profile updated successfully.');
    } catch (err) {
      showStatus(err.message, true);
    } finally {
      btn.disabled = false;
    }
  });
});
