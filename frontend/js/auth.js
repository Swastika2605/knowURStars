/* Login, Email-Verified Password Reset, and Registration interactions */

import { apiFetch, setAuthSession } from './api.js?v=3';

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
      const identInput = document.getElementById('login-ident');
      const pwInput = document.getElementById('login-password');
      const submitBtn = loginForm.querySelector('button[type="submit"]');
      const ident = identInput?.value.trim() || '';
      const password = pwInput?.value || '';

      if (!ident) {
        showAuthError('Please enter your username or email address.');
        identInput?.focus();
        return;
      }
      if (ident.length < 3) {
        showAuthError('Your username or email needs to be at least 3 characters long.');
        identInput?.focus();
        return;
      }
      if (!password) {
        showAuthError('Please enter your password.');
        pwInput?.focus();
        return;
      }

      if (submitBtn) {
        submitBtn.disabled = true;
        submitBtn.textContent = 'Signing In...';
      }
      try {
        const res = await apiFetch('/api/auth/login', {
          method: 'POST',
          body: JSON.stringify({
            username_or_email: ident,
            password,
          }),
        });
        setAuthSession(res.access_token, res.user);
        window.location.href = '/pages/history.html';
      } catch (err) {
        showAuthError(err.message);
        pwInput?.focus();
      } finally {
        if (submitBtn) {
          submitBtn.disabled = false;
          submitBtn.textContent = 'Sign In';
        }
      }
    });
  }

  fpReqForm?.addEventListener('submit', async (e) => {
    e.preventDefault();
    showAuthError(null);
    const btn = document.getElementById('fp-send-btn');
    const fpIdentInput = document.getElementById('fp-ident');
    const ident = fpIdentInput?.value.trim() || '';
    if (!ident) {
      showAuthError('Please enter your username or email address so we can send your reset code.');
      fpIdentInput?.focus();
      return;
    }
    if (ident.length < 3) {
      showAuthError('Your username or email needs to be at least 3 characters long.');
      fpIdentInput?.focus();
      return;
    }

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
    const codeInput = document.getElementById('fp-code');
    const code = codeInput?.value.trim() || '';
    const newPw = document.getElementById('fp-new-password').value;
    const confirmPw = document.getElementById('fp-confirm-password').value;

    if (!code || code.length < 6) {
      showAuthError('Please enter the security code sent to your email.');
      codeInput?.focus();
      return;
    }
    if (newPw !== confirmPw) {
      showAuthError('Your new password and confirmation do not match. Please type both carefully.');
      return;
    }
    if (!isPasswordStrong(newPw)) {
      showAuthError('Your new password needs at least 8 characters, including an uppercase letter, lowercase letter, number, and symbol.');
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
      const usernameInput = document.getElementById('reg-username');
      const emailInput = document.getElementById('reg-email');
      const bdayInput = document.getElementById('reg-birthday');
      const ageInput = document.getElementById('reg-age');
      const pwInput = document.getElementById('reg-password');

      const username = usernameInput?.value.trim() || '';
      const email = emailInput?.value.trim() || '';
      const bdayVal = bdayInput?.value.trim() || null;
      const ageRaw = ageInput?.value.trim() || '';
      const pw = pwInput?.value || '';

      if (!username || username.length < 3) {
        showAuthError('Please choose a username with at least 3 characters.');
        usernameInput?.focus();
        return;
      }
      if (!/^[a-zA-Z0-9_.-]+$/.test(username)) {
        showAuthError('Username can only contain letters, numbers, dots (.), underscores (_), and hyphens (-).');
        usernameInput?.focus();
        return;
      }
      if (!email || !/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email)) {
        showAuthError('Please enter a valid email address (for example, name@example.com).');
        emailInput?.focus();
        return;
      }
      if (!bdayVal && ageRaw) {
        const ageNum = Number(ageRaw);
        if (!Number.isInteger(ageNum) || ageNum < 5 || ageNum > 120) {
          showAuthError('Please enter an age between 5 and 120 years.');
          ageInput?.focus();
          return;
        }
      }
      if (!isPasswordStrong(pw)) {
        showAuthError('Please create a password that meets all 5 requirements shown below.');
        pwInput?.focus();
        return;
      }
      try {
        const res = await apiFetch('/api/auth/register', {
          method: 'POST',
          body: JSON.stringify({
            username,
            email,
            full_name: document.getElementById('reg-fullname').value.trim() || null,
            birthday: bdayVal,
            age: bdayVal ? null : (ageRaw ? Number(ageRaw) : null),
            password: pw,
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
