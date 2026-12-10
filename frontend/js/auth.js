/* Login, Email-Verified Password Reset, and Registration interactions */

import { apiFetch, setAuthSession } from './api.js?v=2';

function showAuthError(msg) {
  const errEl = document.getElementById('auth-error');
  const okEl = document.getElementById('auth-success');
  if (okEl) okEl.classList.add('hidden');
  if (!errEl) return;
  if (!msg) {
    errEl.classList.add('hidden');
    errEl.textContent = '';
  } else {
    errEl.textContent = msg;
    errEl.classList.remove('hidden');
  }
}

function showAuthSuccess(msg) {
  const errEl = document.getElementById('auth-error');
  const okEl = document.getElementById('auth-success');
  if (errEl) errEl.classList.add('hidden');
  if (!okEl) return;
  if (!msg) {
    okEl.classList.add('hidden');
    okEl.textContent = '';
  } else {
    okEl.textContent = msg;
    okEl.classList.remove('hidden');
  }
}

function evaluatePasswordRules(pw) {
  return {
    length: pw.length >= 8,
    upper: /[A-Z]/.test(pw),
    lower: /[a-z]/.test(pw),
    digit: /[0-9]/.test(pw),
    special: /[^A-Za-z0-9]/.test(pw),
  };
}

function bindPasswordCriteria(inputEl, boxEl) {
  if (!inputEl || !boxEl) return;
  const sync = () => {
    const status = evaluatePasswordRules(inputEl.value || '');
    boxEl.querySelectorAll('.pw-criteria-item').forEach((item) => {
      const met = Boolean(status[item.dataset.rule]);
      item.classList.toggle('met', met);
      const checkEl = item.querySelector('.pw-check');
      if (checkEl) checkEl.textContent = met ? '✓' : '•';
    });
  };
  inputEl.addEventListener('input', sync);
  sync();
}

function isPasswordStrong(pw) {
  const s = evaluatePasswordRules(pw || '');
  return s.length && s.upper && s.lower && s.digit && s.special;
}

document.addEventListener('DOMContentLoaded', () => {
  bindPasswordCriteria(
    document.getElementById('reg-password'),
    document.getElementById('reg-pw-criteria')
  );
  bindPasswordCriteria(
    document.getElementById('fp-new-password'),
    document.getElementById('fp-pw-criteria')
  );
  const loginForm = document.getElementById('login-form');
  const forgotPanel = document.getElementById('forgot-password-panel');
  const heading = document.getElementById('auth-heading');
  const subheading = document.getElementById('auth-subheading');
  const forgotPwLink = document.getElementById('forgot-pw-link');
  const backToLoginBtn = document.getElementById('back-to-login-btn');
  const fpReqForm = document.getElementById('forgot-request-form');
  const fpConfirmForm = document.getElementById('forgot-confirm-form');

  let activeResetIdent = '';

  function openForgotMode() {
    showAuthError(null);
    showAuthSuccess(null);
    loginForm?.classList.add('hidden');
    forgotPanel?.classList.remove('hidden');
    if (heading) heading.textContent = 'Reset Password';
    if (subheading) subheading.textContent = 'We will send a single-use security code (valid for 15 minutes) to your registered email address.';
    const typedIdent = document.getElementById('login-ident')?.value.trim();
    const fpIdent = document.getElementById('fp-ident');
    if (typedIdent && fpIdent) fpIdent.value = typedIdent;
    fpIdent?.focus();
  }

  function openLoginMode(prefillIdent = '') {
    showAuthError(null);
    forgotPanel?.classList.add('hidden');
    loginForm?.classList.remove('hidden');
    if (heading) heading.textContent = 'Sign In';
    if (subheading) subheading.textContent = 'Log in to manage your saved night-sky observations and identification history.';
    if (prefillIdent) {
      const loginIdent = document.getElementById('login-ident');
      if (loginIdent) loginIdent.value = prefillIdent;
    }
  }

  forgotPwLink?.addEventListener('click', openForgotMode);
  backToLoginBtn?.addEventListener('click', () => {
    showAuthSuccess(null);
    openLoginMode(activeResetIdent);
  });

  if (loginForm) {
    loginForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      showAuthError(null);
      try {
        const res = await apiFetch('/api/auth/login', {
          method: 'POST',
          body: JSON.stringify({
            username_or_email: document.getElementById('login-ident').value.trim(),
            password: document.getElementById('login-password').value,
          }),
        });
        setAuthSession(res.access_token, res.user);
        window.location.href = '/pages/history.html';
      } catch (err) {
        showAuthError(err.message);
      }
    });
  }

  fpReqForm?.addEventListener('submit', async (e) => {
    e.preventDefault();
    showAuthError(null);
    const btn = document.getElementById('fp-send-btn');
    const ident = document.getElementById('fp-ident').value.trim();
    if (!ident) return;

    btn.disabled = true;
    btn.textContent = 'Sending Email...';
    try {
      const res = await apiFetch('/api/auth/forgot-password', {
        method: 'POST',
        body: JSON.stringify({ username_or_email: ident }),
      });
      activeResetIdent = ident;
      showAuthSuccess(res.message);
      fpConfirmForm?.classList.remove('hidden');
      document.getElementById('fp-code')?.focus();
    } catch (err) {
      showAuthError(err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = 'Email Security Code';
    }
  });

  fpConfirmForm?.addEventListener('submit', async (e) => {
    e.preventDefault();
    showAuthError(null);
    const ident = activeResetIdent || document.getElementById('fp-ident').value.trim();
    const code = document.getElementById('fp-code').value.trim();
    const newPw = document.getElementById('fp-new-password').value;
    const confirmPw = document.getElementById('fp-confirm-password').value;

    if (newPw !== confirmPw) {
      showAuthError('New password and confirmation do not match.');
      return;
    }
    if (!isPasswordStrong(newPw)) {
      showAuthError('Please ensure your new password meets all listed password requirements.');
      return;
    }

    const btn = document.getElementById('fp-reset-btn');
    btn.disabled = true;
    btn.textContent = 'Verifying...';
    try {
      const res = await apiFetch('/api/auth/reset-password', {
        method: 'POST',
        body: JSON.stringify({
          username_or_email: ident,
          reset_code: code,
          new_password: newPw,
        }),
      });
      fpReqForm?.reset();
      fpConfirmForm?.reset();
      fpConfirmForm?.classList.add('hidden');
      openLoginMode(ident);
      showAuthSuccess(res.message);
      document.getElementById('login-password')?.focus();
    } catch (err) {
      showAuthError(err.message);
    } finally {
      btn.disabled = false;
      btn.textContent = 'Verify Code & Update Password';
    }
  });

  const regBday = document.getElementById('reg-birthday');
  const regAge = document.getElementById('reg-age');
  if (regBday && regAge) {
    regBday.max = new Date().toISOString().slice(0, 10);
    regBday.addEventListener('change', () => {
      if (!regBday.value) {
        regAge.readOnly = false;
        return;
      }
      const [by, bm, bd] = regBday.value.split('-').map(Number);
      const now = new Date();
      let age = now.getFullYear() - by;
      if (now.getMonth() + 1 < bm || (now.getMonth() + 1 === bm && now.getDate() < bd)) age -= 1;
      regAge.value = String(age);
      regAge.readOnly = true;
    });
  }

  const regForm = document.getElementById('register-form');
  if (regForm) {
    regForm.addEventListener('submit', async (e) => {
      e.preventDefault();
      showAuthError(null);
      const pw = document.getElementById('reg-password').value;
      if (!isPasswordStrong(pw)) {
        showAuthError('Please ensure your password satisfies all listed requirements.');
        return;
      }
      try {
        const bdayVal = document.getElementById('reg-birthday')?.value.trim() || null;
        const ageVal = document.getElementById('reg-age')?.value.trim();
        const res = await apiFetch('/api/auth/register', {
          method: 'POST',
          body: JSON.stringify({
            username: document.getElementById('reg-username').value.trim(),
            email: document.getElementById('reg-email').value.trim(),
            full_name: document.getElementById('reg-fullname').value.trim() || null,
            birthday: bdayVal,
            age: bdayVal ? null : (ageVal ? Number(ageVal) : null),
            password: document.getElementById('reg-password').value,
          }),
        });
        setAuthSession(res.access_token, res.user);
        window.location.href = '/pages/history.html';
      } catch (err) {
        showAuthError(err.message);
      }
    });
  }
});
