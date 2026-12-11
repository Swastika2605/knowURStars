import { apiFetch } from './api.js';

const section = document.querySelector('.share-card');
if (section) {
  const observationId = Number(new URLSearchParams(window.location.search).get('id'));
  const expiry = document.getElementById('share-expiry-days');
  const createButton = document.getElementById('create-share-btn');
  const revokeButton = document.getElementById('revoke-share-btn');
  const copyButton = document.getElementById('copy-share-btn');
  const linkInput = document.getElementById('share-link-input');
  const statusEl = document.getElementById('share-status');

  const setStatus = (message, kind = '') => {
    statusEl.textContent = message;
    statusEl.classList.remove('error', 'success');
    if (kind) statusEl.classList.add(kind);
  };

  const validId = Number.isSafeInteger(observationId) && observationId > 0;
  if (!validId) {
    setStatus('A valid observation is required to manage a share link.', 'error');
  } else {
    createButton.disabled = false;
    apiFetch(`/api/history/${observationId}/share`)
      .then((state) => {
        revokeButton.disabled = !state.active;
        setStatus(state.active
          ? `An active link expires ${new Date(state.expires_at).toLocaleString()}. Creating a new link will replace it.`
          : 'No active share link. Create one only when you are ready to share this report.');
      })
      .catch((error) => {
        createButton.disabled = true;
        setStatus(`Sharing is unavailable for this observation: ${error.message}`, 'error');
      });

    createButton.addEventListener('click', async () => {
      createButton.disabled = true;
      revokeButton.disabled = true;
      copyButton.disabled = true;
      linkInput.value = '';
      setStatus('Creating a revocable share link…');
      try {
        const result = await apiFetch(`/api/history/${observationId}/share`, {
          method: 'POST',
          body: JSON.stringify({ expires_in_days: Number(expiry.value) }),
        });
        const shareUrl = new URL(result.share_path, window.location.origin);
        if (shareUrl.origin !== window.location.origin || !shareUrl.pathname.startsWith('/pages/share.html')) {
          throw new Error('The server returned an invalid report link.');
        }
        linkInput.value = shareUrl.href;
        copyButton.disabled = false;
        revokeButton.disabled = false;
        setStatus(`Link created. It expires ${new Date(result.expires_at).toLocaleString()}. Anyone with it can view the report.`, 'success');
      } catch (error) {
        setStatus(`Could not create a share link: ${error.message}`, 'error');
      } finally {
        createButton.disabled = false;
      }
    });

    copyButton.addEventListener('click', async () => {
      if (!linkInput.value) return;
      try {
        await navigator.clipboard.writeText(linkInput.value);
        setStatus('Share link copied to the clipboard.', 'success');
      } catch {
        linkInput.focus();
        linkInput.select();
        setStatus('Clipboard access was blocked. The link is selected so you can copy it.', 'error');
      }
    });

    revokeButton.addEventListener('click', async () => {
      revokeButton.disabled = true;
      createButton.disabled = true;
      setStatus('Revoking the active link…');
      try {
        await apiFetch(`/api/history/${observationId}/share`, { method: 'DELETE' });
        linkInput.value = '';
        copyButton.disabled = true;
        setStatus('Share link revoked. Existing copies no longer open the report.', 'success');
      } catch (error) {
        setStatus(`Could not revoke the share link: ${error.message}`, 'error');
        revokeButton.disabled = false;
      } finally {
        createButton.disabled = false;
      }
    });
  }
}
