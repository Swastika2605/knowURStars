/* Bespoke celestial SVG avatar library tailored to the knowUR.STARS observatory palette */

export const AVATAR_OPTIONS = [
  { id: 'initial', label: 'Initial' },
  { id: 'polaris', label: 'Polaris' },
  { id: 'saturn', label: 'Saturn' },
  { id: 'crescent', label: 'Lunar' },
  { id: 'constellation', label: 'Asterism' },
  { id: 'nebula', label: 'Spiral' },
  { id: 'telescope', label: 'Refractor' },
  { id: 'solar', label: 'Eclipse' },
];

function getInitialChar(user) {
  const raw = (user?.full_name || user?.username || 'U').trim();
  return (raw[0] || 'U').toUpperCase();
}

export function getAvatarSvg(avatarId, user) {
  const letter = getInitialChar(user).replace(/[<>&"']/g, '');
  switch (avatarId) {
    case 'polaris':
      return `
        <svg viewBox="0 0 48 48" width="100%" height="100%" fill="none">
          <circle cx="24" cy="24" r="18" stroke="rgba(125,211,252,0.28)" stroke-width="1" stroke-dasharray="2.5 2.5"/>
          <path d="M24 7L27.2 20.8L41 24L27.2 27.2L24 41L20.8 27.2L7 24L20.8 20.8L24 7Z" fill="rgba(232,196,118,0.24)" stroke="#e8c476" stroke-width="1.5"/>
          <circle cx="24" cy="24" r="2.6" fill="#ffffff"/>
        </svg>`;
    case 'saturn':
      return `
        <svg viewBox="0 0 48 48" width="100%" height="100%" fill="none">
          <circle cx="24" cy="24" r="9.5" fill="rgba(125,211,252,0.2)" stroke="#7dd3fc" stroke-width="1.5"/>
          <ellipse cx="24" cy="24" rx="19" ry="6" transform="rotate(-24 24 24)" stroke="#e8c476" stroke-width="1.6"/>
          <circle cx="35" cy="13" r="1.4" fill="#e8c476"/>
        </svg>`;
    case 'crescent':
      return `
        <svg viewBox="0 0 48 48" width="100%" height="100%" fill="none">
          <path d="M28.5 11.5A12.5 12.5 0 1 0 36.5 31.5A10 10 0 1 1 28.5 11.5Z" fill="rgba(232,196,118,0.22)" stroke="#e8c476" stroke-width="1.5"/>
          <circle cx="33" cy="15" r="1.6" fill="#7dd3fc"/>
          <circle cx="37" cy="21" r="1.1" fill="#f8fafc"/>
        </svg>`;
    case 'constellation':
      return `
        <svg viewBox="0 0 48 48" width="100%" height="100%" fill="none">
          <path d="M12 18L20 14L28 24L37 16L33 32L20 34" stroke="rgba(125,211,252,0.65)" stroke-width="1.4"/>
          <circle cx="12" cy="18" r="2.2" fill="#e8c476"/>
          <circle cx="20" cy="14" r="2" fill="#ffffff"/>
          <circle cx="28" cy="24" r="2.4" fill="#7dd3fc"/>
          <circle cx="37" cy="16" r="2.1" fill="#e8c476"/>
          <circle cx="33" cy="32" r="1.8" fill="#ffffff"/>
          <circle cx="20" cy="34" r="2.2" fill="#7dd3fc"/>
        </svg>`;
    case 'nebula':
      return `
        <svg viewBox="0 0 48 48" width="100%" height="100%" fill="none">
          <ellipse cx="24" cy="24" rx="16" ry="7.5" transform="rotate(-28 24 24)" stroke="#7dd3fc" stroke-width="1.3" opacity="0.8"/>
          <ellipse cx="24" cy="24" rx="11" ry="5" transform="rotate(-28 24 24)" stroke="#e8c476" stroke-width="1.3"/>
          <circle cx="24" cy="24" r="3" fill="#f8fafc"/>
          <circle cx="13" cy="17" r="1.1" fill="#e8c476"/>
          <circle cx="36" cy="30" r="1.1" fill="#7dd3fc"/>
        </svg>`;
    case 'telescope':
      return `
        <svg viewBox="0 0 48 48" width="100%" height="100%" fill="none">
          <path d="M13 28L32 15L36 21L17 34Z" fill="rgba(232,196,118,0.18)" stroke="#e8c476" stroke-width="1.5"/>
          <path d="M23 29L18 39M23 29L28 39" stroke="#7dd3fc" stroke-width="1.5" stroke-linecap="round"/>
          <circle cx="38" cy="12" r="1.6" fill="#7dd3fc"/>
        </svg>`;
    case 'solar':
      return `
        <svg viewBox="0 0 48 48" width="100%" height="100%" fill="none">
          <circle cx="24" cy="24" r="14" stroke="rgba(232,196,118,0.38)" stroke-width="1" stroke-dasharray="2 3"/>
          <circle cx="24" cy="24" r="8.5" fill="#03060f" stroke="#e8c476" stroke-width="2"/>
          <path d="M31.5 18.5A8.5 8.5 0 0 1 32 27" stroke="#7dd3fc" stroke-width="2" stroke-linecap="round"/>
        </svg>`;
    case 'initial':
    default:
      return `<span class="avatar-monogram">${letter}</span>`;
  }
}

export function renderAvatarBadgeHtml(user, sizePx = 22) {
  const id = user?.avatar_id || 'initial';
  return `<span class="celestial-avatar" style="width:${sizePx}px;height:${sizePx}px;font-size:${Math.round(sizePx * 0.48)}px;">${getAvatarSvg(id, user)}</span>`;
}
