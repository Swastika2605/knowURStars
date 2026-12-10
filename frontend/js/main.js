/* Global architectural navigation bar, multi-spectral starfield, and auth state */

import { clearAuthSession, getStoredUser } from './api.js';
import { renderAvatarBadgeHtml } from './avatars.js';

const NAV_MENU = [
  { label: 'Home', href: '/' },
  {
    label: 'Observe',
    children: [
      {
        label: 'Upload Photograph',
        desc: 'Quality check, enhance & plate-solve night-sky images',
        href: '/pages/upload.html',
      },
      {
        label: 'Explore Live Sky',
        desc: 'Real-time WebSocket camera HUD & quality alerts',
        href: '/pages/live-sky.html',
      },
    ],
  },
  {
    label: 'Atlas',
    children: [
      {
        label: 'Star Explorer',
        desc: 'Browse integrated Gaia DR3, Hipparcos & SIMBAD stars',
        href: '/pages/star-explorer.html',
      },
      {
        label: 'Constellation Explorer',
        desc: 'Interactive J2000 asterisms, mythology & key stars',
        href: '/pages/constellation-explorer.html',
      },
      {
        label: 'Data Insights',
        desc: 'Magnitude, distance & spectral distribution analytics',
        href: '/pages/data-insights.html',
      },
    ],
  },
  { label: 'Academy', href: '/pages/learning.html' },
  { label: 'My Observations', href: '/pages/history.html' },
];

function isPathActive(href, currentPath) {
  if (href === '/') {
    return currentPath === '/' || currentPath === '/index.html';
  }
  return currentPath === href;
}

export function initNavigation() {
  const mount = document.getElementById('site-nav-mount');
  if (!mount) return;

  const path = window.location.pathname;
  const user = getStoredUser();

  const dockHtml = NAV_MENU.map((item, idx) => {
    if (!item.children) {
      const active = isPathActive(item.href, path) || (item.href === '/pages/upload.html' && path === '/pages/results.html');
      return `
        <div class="nav-item">
          <a class="nav-trigger ${active ? 'active' : ''}" href="${item.href}">${item.label}</a>
        </div>
      `;
    }

    const childActive = item.children.some(
      (c) => isPathActive(c.href, path) || (c.href === '/pages/upload.html' && path === '/pages/results.html')
    );

    const subHtml = item.children
      .map((c) => {
        const subAct = isPathActive(c.href, path) || (c.href === '/pages/upload.html' && path === '/pages/results.html');
        return `
          <a class="nav-sublink ${subAct ? 'active' : ''}" href="${c.href}">
            <span class="nav-sublink-title">${c.label}</span>
            <span class="nav-sublink-desc">${c.desc}</span>
          </a>
        `;
      })
      .join('');

    return `
      <div class="nav-item" data-dropdown="${idx}">
        <button class="nav-trigger ${childActive ? 'active' : ''}" type="button" aria-expanded="false">
          <span>${item.label}</span>
          <svg class="nav-chevron" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2">
            <path d="M6 9l6 6 6-6" />
          </svg>
        </button>
        <div class="nav-dropdown" role="menu">${subHtml}</div>
      </div>
    `;
  }).join('');

  const authHtml = user
    ? `<a id="nav-profile-link" class="badge badge-gold profile-pill-link" href="/pages/profile.html" title="Open Observer Profile" style="gap:0.45rem;padding:0.24rem 0.65rem 0.24rem 0.3rem;">${renderAvatarBadgeHtml(user, 20)}<span>@${escapeHtml(user.username)}</span></a>
       <button id="global-logout-btn" class="btn btn-secondary btn-sm" type="button">Logout</button>`
    : `<a class="btn btn-secondary btn-sm" href="/pages/login.html">Sign In</a>
       <a class="btn btn-primary btn-sm" href="/pages/register.html">Join</a>`;

  mount.innerHTML = `
    <header class="site-nav">
      <div class="nav-inner">
        <a class="brand-link" href="/">
          <span class="brand-mark" aria-hidden="true">
            <svg width="18" height="18" viewBox="0 0 24 24" fill="none">
              <circle cx="12" cy="12" r="9.5" stroke="rgba(232,196,118,0.5)" stroke-width="1" stroke-dasharray="2 2.5"/>
              <path d="M12 3L14 10L21 12L14 14L12 21L10 14L3 12L10 10L12 3Z" stroke="#e8c476" stroke-width="1.4" fill="rgba(232,196,118,0.18)"/>
            </svg>
          </span>
          <span>
            <span class="brand-wordmark">knowUR<span class="brand-dot">.STARS</span></span>
            <span class="brand-sub">Celestial Observatory</span>
          </span>
        </a>
        <button class="nav-toggle" id="nav-toggle-btn" type="button" aria-label="Toggle navigation">Menu ▾</button>
        <nav class="nav-dock" id="nav-dock-list" aria-label="Main navigation">${dockHtml}</nav>
        <div class="nav-auth">${authHtml}</div>
      </div>
    </header>
  `;

  const toggleBtn = document.getElementById('nav-toggle-btn');
  const dockList = document.getElementById('nav-dock-list');
  if (toggleBtn && dockList) {
    toggleBtn.addEventListener('click', () => dockList.classList.toggle('open'));
  }

  const dropdownItems = Array.from(mount.querySelectorAll('.nav-item[data-dropdown]'));
  const closeAllDropdowns = (except = null) => {
    dropdownItems.forEach((el) => {
      if (el !== except) {
        el.classList.remove('open');
        el.querySelector('.nav-trigger')?.setAttribute('aria-expanded', 'false');
      }
    });
  };

  dropdownItems.forEach((el) => {
    const btn = el.querySelector('.nav-trigger');
    btn?.addEventListener('click', (e) => {
      e.stopPropagation();
      const willOpen = !el.classList.contains('open');
      closeAllDropdowns(el);
      el.classList.toggle('open', willOpen);
      btn.setAttribute('aria-expanded', String(willOpen));
    });
  });

  document.addEventListener('click', () => closeAllDropdowns());
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') closeAllDropdowns();
  });

  const logoutBtn = document.getElementById('global-logout-btn');
  if (logoutBtn) {
    logoutBtn.addEventListener('click', async () => {
      try {
        const token = localStorage.getItem('knowurstars_token');
        await fetch('/api/auth/logout', {
          method: 'POST',
          headers: token ? { Authorization: `Bearer ${token}` } : {},
        });
      } catch {
        // Ignore network errors during logout cleanup
      }
      clearAuthSession();
      window.location.href = '/';
    });
  }
}

export function initFooter() {
  const mount = document.getElementById('site-footer-mount');
  if (!mount) return;
  mount.innerHTML = `
    <footer class="site-footer">
      <div class="footer-inner">
        <div><strong style="font-family:var(--font-display);font-size:1.02rem;color:var(--text-primary);">knowUR.STARS</strong> — Look Up. Discover. Know Your Stars.</div>
        <div class="mono">ESA Gaia DR3 · Hipparcos (I/239) · CDS SIMBAD · IAU Patterns</div>
      </div>
    </footer>
  `;
}

export function initAmbientStarfield() {
  const canvas = document.getElementById('ambient-starfield');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const spectralPalette = [
    '186, 230, 253',
    '248, 250, 252',
    '244, 217, 152',
    '196, 181, 253',
    '253, 186, 116',
  ];
  let stars = [];
  let meteors = [];
  let sparks = [];
  let ripples = [];
  let nextMeteorAt = performance.now() + 900;
  const pointer = { x: -9999, y: -9999, nx: 0, ny: 0, tx: 0, ty: 0, active: false };

  function resize() {
    canvas.width = window.innerWidth;
    canvas.height = window.innerHeight;
    const count = Math.min(260, Math.floor((canvas.width * canvas.height) / 6200));
    stars = Array.from({ length: count }, () => {
      const depth = 0.3 + Math.random() * 0.9;
      return {
        x: Math.random() * canvas.width,
        y: Math.random() * canvas.height,
        r: (Math.random() * 1.45 + 0.3) * (0.65 + depth * 0.45),
        a: Math.random() * 0.65 + 0.18,
        phase: Math.random() * Math.PI * 2,
        speed: 0.008 + Math.random() * 0.018,
        depth,
        vx: (Math.random() - 0.5) * 0.06 * depth,
        vy: (-0.02 - Math.random() * 0.05) * depth,
        rgb: spectralPalette[Math.floor(Math.random() * spectralPalette.length)],
      };
    });
  }

  function spawnMeteor() {
    const startX = Math.random() * canvas.width * 0.85 + canvas.width * 0.08;
    const startY = Math.random() * canvas.height * 0.35;
    const angle = Math.PI * (0.64 + Math.random() * 0.18);
    const speed = 10 + Math.random() * 7;
    meteors.push({
      x: startX,
      y: startY,
      vx: Math.cos(angle) * speed,
      vy: Math.sin(angle) * speed,
      len: 95 + Math.random() * 85,
      life: 1.0,
      decay: 0.017 + Math.random() * 0.012,
    });
  }

  if (!reducedMotion) {
    window.addEventListener('pointermove', (e) => {
      pointer.x = e.clientX;
      pointer.y = e.clientY;
      pointer.tx = (e.clientX / Math.max(1, canvas.width) - 0.5) * 24;
      pointer.ty = (e.clientY / Math.max(1, canvas.height) - 0.5) * 24;
      pointer.active = true;
    });
    window.addEventListener('pointerleave', () => {
      pointer.active = false;
    });
    window.addEventListener('pointerdown', (e) => {
      ripples.push({ x: e.clientX, y: e.clientY, r: 4, maxR: 78, life: 1.0 });
    });
  }

  function render(now) {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    if (!reducedMotion) {
      pointer.nx += (pointer.tx - pointer.nx) * 0.05;
      pointer.ny += (pointer.ty - pointer.ny) * 0.05;
    }

    const nearCursor = [];
    for (const s of stars) {
      if (!reducedMotion) {
        s.phase += s.speed;
        s.x += s.vx;
        s.y += s.vy;
        if (s.x < -4) s.x = canvas.width + 4;
        if (s.x > canvas.width + 4) s.x = -4;
        if (s.y < -4) s.y = canvas.height + 4;
      }
      const px = s.x - pointer.nx * s.depth;
      const py = s.y - pointer.ny * s.depth;
      const alpha = reducedMotion ? s.a : s.a * (0.58 + 0.42 * Math.sin(s.phase));

      if (s.r > 1.35) {
        const halo = ctx.createRadialGradient(px, py, 0, px, py, s.r * 3.2);
        halo.addColorStop(0, `rgba(${s.rgb}, ${(alpha * 0.55).toFixed(3)})`);
        halo.addColorStop(1, `rgba(${s.rgb}, 0)`);
        ctx.beginPath();
        ctx.arc(px, py, s.r * 3.2, 0, Math.PI * 2);
        ctx.fillStyle = halo;
        ctx.fill();
      }

      ctx.beginPath();
      ctx.arc(px, py, s.r, 0, Math.PI * 2);
      ctx.fillStyle = `rgba(${s.rgb}, ${alpha.toFixed(3)})`;
      ctx.fill();

      if (pointer.active && !reducedMotion) {
        const dist = Math.hypot(pointer.x - px, pointer.y - py);
        if (dist < 145) {
          nearCursor.push({ px, py, dist, rgb: s.rgb });
        }
      }
    }

    // Transient constellation filaments around cursor
    if (nearCursor.length) {
      ctx.save();
      for (let i = 0; i < nearCursor.length; i++) {
        const a = nearCursor[i];
        const cursorAlpha = (1 - a.dist / 145) * 0.24;
        ctx.beginPath();
        ctx.moveTo(a.px, a.py);
        ctx.lineTo(pointer.x, pointer.y);
        ctx.strokeStyle = `rgba(232, 196, 118, ${cursorAlpha.toFixed(3)})`;
        ctx.lineWidth = 0.75;
        ctx.stroke();

        for (let j = i + 1; j < nearCursor.length; j++) {
          const b = nearCursor[j];
          const pairDist = Math.hypot(a.px - b.px, a.py - b.py);
          if (pairDist < 105) {
            const pairAlpha = (1 - pairDist / 105) * 0.2;
            ctx.beginPath();
            ctx.moveTo(a.px, a.py);
            ctx.lineTo(b.px, b.py);
            ctx.strokeStyle = `rgba(125, 211, 252, ${pairAlpha.toFixed(3)})`;
            ctx.lineWidth = 0.65;
            ctx.stroke();
          }
        }
      }
      ctx.restore();
    }

    if (!reducedMotion) {
      if (now >= nextMeteorAt) {
        spawnMeteor();
        nextMeteorAt = now + 2200 + Math.random() * 2400;
      }

      for (let i = meteors.length - 1; i >= 0; i--) {
        const m = meteors[i];
        m.x += m.vx;
        m.y += m.vy;
        m.life -= m.decay;
        if (Math.random() < 0.65) {
          sparks.push({
            x: m.x,
            y: m.y,
            vx: (Math.random() - 0.5) * 0.8,
            vy: (Math.random() - 0.5) * 0.8,
            r: Math.random() * 1.1 + 0.4,
            life: m.life * 0.85,
          });
        }
        if (m.life <= 0) {
          meteors.splice(i, 1);
          continue;
        }
        const mag = Math.hypot(m.vx, m.vy) || 1;
        const tailX = m.x - (m.vx / mag) * m.len * m.life;
        const tailY = m.y - (m.vy / mag) * m.len * m.life;
        const grad = ctx.createLinearGradient(tailX, tailY, m.x, m.y);
        grad.addColorStop(0, 'rgba(129, 140, 248, 0)');
        grad.addColorStop(0.55, `rgba(125, 211, 252, ${(0.38 * m.life).toFixed(3)})`);
        grad.addColorStop(1, `rgba(255, 250, 235, ${(0.96 * m.life).toFixed(3)})`);
        ctx.beginPath();
        ctx.moveTo(tailX, tailY);
        ctx.lineTo(m.x, m.y);
        ctx.strokeStyle = grad;
        ctx.lineWidth = 1.8;
        ctx.stroke();

        ctx.beginPath();
        ctx.arc(m.x, m.y, 2.0, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(232, 196, 118, ${(0.95 * m.life).toFixed(3)})`;
        ctx.fill();
      }

      for (let i = sparks.length - 1; i >= 0; i--) {
        const sp = sparks[i];
        sp.x += sp.vx;
        sp.y += sp.vy;
        sp.life -= 0.038;
        if (sp.life <= 0) {
          sparks.splice(i, 1);
          continue;
        }
        ctx.beginPath();
        ctx.arc(sp.x, sp.y, sp.r, 0, Math.PI * 2);
        ctx.fillStyle = `rgba(232, 196, 118, ${(sp.life * 0.7).toFixed(3)})`;
        ctx.fill();
      }

      for (let i = ripples.length - 1; i >= 0; i--) {
        const rp = ripples[i];
        rp.r += 2.6;
        rp.life -= 0.028;
        if (rp.life <= 0) {
          ripples.splice(i, 1);
          continue;
        }
        ctx.beginPath();
        ctx.arc(rp.x, rp.y, rp.r, 0, Math.PI * 2);
        ctx.strokeStyle = `rgba(232, 196, 118, ${(rp.life * 0.35).toFixed(3)})`;
        ctx.lineWidth = 1.1;
        ctx.stroke();
      }

      requestAnimationFrame(render);
    }
  }

  resize();
  window.addEventListener('resize', resize);
  requestAnimationFrame(render);
}

export function initScrollReveals() {
  const targets = document.querySelectorAll('.reveal-on-scroll, .glass-card:not(.sticky-panel)');
  if (!targets.length) return;
  const reducedMotion = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

  targets.forEach((el, idx) => {
    if (!el.classList.contains('reveal-on-scroll')) {
      el.classList.add('reveal-on-scroll');
    }
    el.style.transitionDelay = `${Math.min((idx % 5) * 65, 260)}ms`;
  });

  if (reducedMotion || !('IntersectionObserver' in window)) {
    targets.forEach((el) => el.classList.add('revealed'));
    return;
  }

  const observer = new IntersectionObserver(
    (entries) => {
      for (const entry of entries) {
        if (entry.isIntersecting) {
          entry.target.classList.add('revealed');
          observer.unobserve(entry.target);
        }
      }
    },
    { threshold: 0.01, rootMargin: '0px 0px 100px 0px' }
  );

  targets.forEach((el) => observer.observe(el));
}

export function initScrollProgress() {
  const bar = document.createElement('div');
  bar.className = 'scroll-progress-line';
  document.body.appendChild(bar);

  function update() {
    const doc = document.documentElement;
    const max = Math.max(1, doc.scrollHeight - window.innerHeight);
    const pct = Math.min(100, Math.max(0, (window.scrollY / max) * 100));
    bar.style.width = `${pct.toFixed(1)}%`;
  }

  window.addEventListener('scroll', update, { passive: true });
  window.addEventListener('resize', update);
  update();
}

export function escapeHtml(str) {
  if (str === null || str === undefined) return '';
  return String(str)
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

document.addEventListener('DOMContentLoaded', () => {
  initNavigation();
  initFooter();
  initAmbientStarfield();
  initScrollReveals();
  initScrollProgress();
});
