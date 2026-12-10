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

export async function apiFetch(path, options = {}) {
  const token = getAuthToken();
  const headers = new Headers(options.headers || {});
  if (token) {
    headers.set('Authorization', `Bearer ${token}`);
  }
  if (!(options.body instanceof FormData) && !headers.has('Content-Type') && options.body) {
    headers.set('Content-Type', 'application/json');
  }

  const resp = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  const contentType = resp.headers.get('content-type') || '';
  const data = contentType.includes('application/json') ? await resp.json() : await resp.text();
  if (!resp.ok) {
    const msg = (data && data.detail) ? data.detail : `Request failed (${resp.status})`;
    throw new Error(typeof msg === 'string' ? msg : JSON.stringify(msg));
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
