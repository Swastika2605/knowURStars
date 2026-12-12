/* Backend Fetch API & auth token communication layer */

const API_BASE = '';

export function getAuthToken() {
  return localStorage.getItem('knowurstars_token');
}

export function setAuthSession(token, user) {
  localStorage.setItem('knowurstars_token', token);
  localStorage.setItem('knowurstars_user', JSON.stringify(user));
}

export function clearAuthSession() {
  localStorage.removeItem('knowurstars_token');
  localStorage.removeItem('knowurstars_user');
}

export function getStoredUser() {
  try {
    const raw = localStorage.getItem('knowurstars_user');
    return raw ? JSON.parse(raw) : null;
  } catch {
    return null;
  }
}

const FIELD_LABELS = {
  username_or_email: 'Username or email',
  username: 'Username',
  email: 'Email address',
  password: 'Password',
  new_password: 'New password',
  current_password: 'Current password',
  reset_code: 'Security code',
  full_name: 'Full name',
  birthday: 'Birthday',
  age: 'Age',
};

function formatSingleValidationIssue(item) {
  if (!item || typeof item !== 'object') return String(item || 'Please check your input and try again.');
  const loc = Array.isArray(item.loc) ? item.loc : [];
  const rawField = String(loc[loc.length - 1] || '');
  const label = FIELD_LABELS[rawField] || rawField.replaceAll('_', ' ') || 'This field';
  let rawMsg = String(item.msg || '').replace(/^Value error,\s*/i, '').trim();
  const type = String(item.type || '');

  if (type === 'missing' || /field required/i.test(rawMsg)) {
    return `Please enter your ${label.toLowerCase()}.`;
  }
  if (type === 'string_too_short' || /at least (\d+) characters/i.test(rawMsg)) {
    const m = rawMsg.match(/(\d+)/);
    const minLen = item.ctx?.min_length ?? (m ? m[1] : null);
    return minLen ? `${label} must be at least ${minLen} characters long.` : `${label} is too short.`;
  }
  if (type === 'string_too_long' || /at most (\d+) characters/i.test(rawMsg)) {
    const m = rawMsg.match(/(\d+)/);
    const maxLen = item.ctx?.max_length ?? (m ? m[1] : null);
    return maxLen ? `${label} cannot be longer than ${maxLen} characters.` : `${label} is too long.`;
  }
  if (rawField === 'username' && (type === 'string_pattern_mismatch' || /match pattern/i.test(rawMsg))) {
    return 'Username can only use letters, numbers, dots (.), underscores (_), and hyphens (-).';
  }
  if (/valid email|an email address/i.test(rawMsg)) {
    return 'Please enter a valid email address (for example, name@example.com).';
  }
  if (rawField === 'age' && /greater_than_equal|less_than_equal/i.test(type)) {
    return 'Please enter an age between 5 and 120 years.';
  }
  if (rawMsg) {
    return rawMsg.endsWith('.') ? rawMsg : `${rawMsg}.`;
  }
  return `Please check your ${label.toLowerCase()} and try again.`;
}

export function formatApiError(detail, status = 0) {
  if (typeof detail === 'string') {
    const cleaned = detail.replace(/^Value error,\s*/i, '').trim();
    if (cleaned) return cleaned;
  }
  if (Array.isArray(detail) && detail.length > 0) {
    const unique = [...new Set(detail.map(formatSingleValidationIssue))];
    return unique.join(' ');
  }
  if (status === 401) {
    return 'The username/email or password you entered is incorrect. Please try again.';
  }
  if (status === 403) {
    return 'You do not have permission to do that.';
  }
  if (status >= 500) {
    return 'Something went wrong on our side. Please try again in a moment.';
  }
  return 'Something went wrong. Please check your details and try again.';
}

export async function apiFetch(path, options = {}) {
  const token = getAuthToken();
  const headers = new Headers(options.headers || {});
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  if (!(options.body instanceof FormData) && !headers.has('Content-Type') && options.body) {
    headers.set('Content-Type', 'application/json');
  }

  let resp;
  try {
    resp = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers,
    });
  } catch {
    throw new Error('Could not connect to the server. Please check your internet connection and try again.');
  }

  const contentType = resp.headers.get('content-type') || '';
  const data = contentType.includes('application/json') ? await resp.json() : await resp.text();
  if (!resp.ok) {
    throw new Error(formatApiError(data?.detail, resp.status));
  }
  return data;
}

export function uploadWithProgress(url, formData, onProgress) {
  return new Promise((resolve, reject) => {
    const xhr = new XMLHttpRequest();
    xhr.open('POST', url, true);
    const token = getAuthToken();
    if (token) {
      xhr.setRequestHeader('Authorization', `Bearer ${token}`);
    }
    xhr.upload.onprogress = (evt) => {
      if (evt.lengthComputable && typeof onProgress === 'function') {
        onProgress(Math.round((evt.loaded / evt.total) * 100));
      }
    };
    xhr.onload = () => {
      try {
        const parsed = JSON.parse(xhr.responseText);
        if (xhr.status >= 200 && xhr.status < 300) {
          resolve(parsed);
        } else {
          const rawDetail = parsed?.detail;
          const msg = typeof rawDetail === 'string'
            ? rawDetail
            : rawDetail
              ? JSON.stringify(rawDetail)
              : `Upload failed (${xhr.status})`;
          reject(new Error(msg));
        }
      } catch {
        reject(new Error(`Unexpected response (${xhr.status})`));
      }
    };
    xhr.onerror = () => reject(new Error('Network error while uploading image.'));
    xhr.send(formData);
  });
}
