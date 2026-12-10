/* knowUR.STARS — Interactive 3D Celestial Sphere, Spectral Star Forge, & 3D Matrix */

const reducedMotion = () => window.matchMedia('(prefers-reduced-motion: reduce)').matches;

function escapeHtml(str) {
  return String(str ?? '')
    .replaceAll('&', '&amp;')
    .replaceAll('<', '&lt;')
    .replaceAll('>', '&gt;')
    .replaceAll('"', '&quot;')
    .replaceAll("'", '&#39;');
}

function animateMetric(el, targetValue, duration = 1200) {
  if (!el) return;
  const target = Number(targetValue) || 0;
  if (reducedMotion() || target <= 0) {
    el.textContent = target.toLocaleString();
    return;
  }

  const start = performance.now();
  function tick(now) {
    const t = Math.min(1, (now - start) / duration);
    const eased = 1 - Math.pow(1 - t, 3);
    el.textContent = Math.round(target * eased).toLocaleString();
    if (t < 1) requestAnimationFrame(tick);
    else el.textContent = target.toLocaleString();
  }
  requestAnimationFrame(tick);
}

async function loadHeroMetrics() {
  try {
    const resp = await fetch('/api/analytics/overview');
    if (!resp.ok) return;
    const data = await resp.json();
    const s = data.summary || {};
    animateMetric(document.getElementById('stat-stars-count'), s.total_catalogued_stars ?? 0, 1250);
    animateMetric(document.getElementById('stat-cross-count'), s.total_cross_matches ?? 0, 1350);
    animateMetric(document.getElementById('stat-obs-count'), s.total_observations_analyzed ?? 0, 1050);
  } catch (err) {
    console.warn('Hero metrics unavailable:', err);
  }
}

function initMatrixSpotlights() {
  const cells = document.querySelectorAll('.matrix-cell');
  const reduce = reducedMotion();
  cells.forEach((cell) => {
    cell.addEventListener('pointermove', (e) => {
      const rect = cell.getBoundingClientRect();
      const x = e.clientX - rect.left;
      const y = e.clientY - rect.top;
      cell.style.setProperty('--mx', `${x.toFixed(1)}px`);
      cell.style.setProperty('--my', `${y.toFixed(1)}px`);
      if (!reduce) {
        const nx = x / Math.max(1, rect.width) - 0.5;
        const ny = y / Math.max(1, rect.height) - 0.5;
        cell.style.setProperty('--rx', `${(-ny * 5.2).toFixed(2)}deg`);
        cell.style.setProperty('--ry', `${(nx * 5.2).toFixed(2)}deg`);
        cell.style.setProperty('--ty', '-3px');
      }
    });
    cell.addEventListener('pointerleave', () => {
      cell.style.setProperty('--rx', '0deg');
      cell.style.setProperty('--ry', '0deg');
      cell.style.setProperty('--ty', '0px');
    });
  });
}

/* ====== 3D Celestial Sphere Projection Helpers ====== */
const DEG2RAD = Math.PI / 180;

function raDecToUnitVec(raDeg, decDeg) {
  const ra = raDeg * DEG2RAD;
  const dec = decDeg * DEG2RAD;
  const cosD = Math.cos(dec);
  return {
    x: cosD * Math.cos(ra),
    y: Math.sin(dec),
    z: cosD * Math.sin(ra),
  };
}

function projectSphere3D(raDeg, decDeg, viewRaDeg, viewDecDeg, cx, cy, sphereRadius) {
  const dRa = (raDeg - viewRaDeg) * DEG2RAD;
  const dec = decDeg * DEG2RAD;
  const pitch = viewDecDeg * DEG2RAD;

  const cosDec = Math.cos(dec);
  const sinDec = Math.sin(dec);
  const cosPitch = Math.cos(pitch);
  const sinPitch = Math.sin(pitch);

  // Sky orientation: East (+dRa) to the left, North (+dec) up
  const x1 = cosDec * Math.sin(dRa);
  const y1 = sinDec;
  const z1 = cosDec * Math.cos(dRa);

  const x2 = x1;
  const y2 = y1 * cosPitch - z1 * sinPitch;
  const z2 = y1 * sinPitch + z1 * cosPitch;

  // Gentle perspective depth enhancement on front hemisphere
  const persp = 1 + z2 * 0.06;
  return {
    x: cx - sphereRadius * x2 * persp,
    y: cy - sphereRadius * y2 * persp,
    z: z2,
  };
}

function drawDiffractionSpike(ctx, x, y, radius, alpha, isWarm, sweepBoost = 0) {
  const r = radius * (1 + sweepBoost * 0.28);
  const coreRgb = isWarm ? '248, 224, 166' : '186, 230, 255';
  const glow = ctx.createRadialGradient(x, y, 0, x, y, r * 4.5);
  glow.addColorStop(0, `rgba(255, 255, 255, ${Math.min(1, alpha + 0.22).toFixed(3)})`);
  glow.addColorStop(0.28, `rgba(${coreRgb}, ${Math.min(0.92, alpha * 0.68 + sweepBoost * 0.26).toFixed(3)})`);
  glow.addColorStop(1, 'rgba(125, 211, 252, 0)');
  ctx.beginPath();
  ctx.arc(x, y, r * 4.5, 0, Math.PI * 2);
  ctx.fillStyle = glow;
  ctx.fill();

  if (r >= 2.0) {
    const spikeLen = r * (3.8 + sweepBoost * 1.7);
    ctx.save();
    ctx.strokeStyle = `rgba(${coreRgb}, ${Math.min(0.92, alpha * 0.72 + sweepBoost * 0.24).toFixed(3)})`;
    ctx.lineWidth = 0.9;
    ctx.beginPath();
    ctx.moveTo(x - spikeLen, y);
    ctx.lineTo(x + spikeLen, y);
    ctx.moveTo(x, y - spikeLen);
    ctx.lineTo(x, y + spikeLen);
    ctx.stroke();
    ctx.restore();
  }

  ctx.beginPath();
  ctx.arc(x, y, r, 0, Math.PI * 2);
  ctx.fillStyle = `rgba(255, 255, 255, ${alpha.toFixed(3)})`;
  ctx.fill();
}

function drawOrbitNodeWithTrail(ctx, rx, ry, theta, trailDir, colorRgb, radius) {
  ctx.save();
  const steps = 20;
  for (let s = 0; s < steps; s++) {
    const t0 = theta - trailDir * (s * 0.045);
    const t1 = theta - trailDir * ((s + 1) * 0.045);
    const fade = (1 - s / steps) * 0.62;
    ctx.beginPath();
    ctx.moveTo(Math.cos(t0) * rx, Math.sin(t0) * ry);
    ctx.lineTo(Math.cos(t1) * rx, Math.sin(t1) * ry);
    ctx.strokeStyle = `rgba(${colorRgb}, ${fade.toFixed(3)})`;
    ctx.lineWidth = Math.max(0.6, radius * (1 - s / steps));
    ctx.stroke();
  }

  const nx = Math.cos(theta) * rx;
  const ny = Math.sin(theta) * ry;
  const glow = ctx.createRadialGradient(nx, ny, 0, nx, ny, radius * 4.6);
  glow.addColorStop(0, 'rgba(255, 255, 255, 0.98)');
  glow.addColorStop(0.35, `rgba(${colorRgb}, 0.72)`);
  glow.addColorStop(1, `rgba(${colorRgb}, 0)`);
  ctx.beginPath();
  ctx.arc(nx, ny, radius * 4.6, 0, Math.PI * 2);
  ctx.fillStyle = glow;
  ctx.fill();

  ctx.beginPath();
  ctx.arc(nx, ny, radius, 0, Math.PI * 2);
  ctx.fillStyle = '#ffffff';
  ctx.fill();
  ctx.restore();
}

function shortestRaDelta(targetRa, currentRa) {
  let d = ((targetRa - currentRa + 540) % 360) - 180;
  return d;
}

function formatRaDec(raDeg, decDeg) {
  const normRa = ((raDeg % 360) + 360) % 360;
  const raHours = Math.floor((normRa / 15) % 24);
  const raMin = Math.floor(((normRa / 15) % 1) * 60);
  const clampedDec = Math.max(-90, Math.min(90, decDeg));
  const sign = clampedDec >= 0 ? '+' : '−';
  return `RA ${String(raHours).padStart(2, '0')}h ${String(raMin).padStart(2, '0')}m · Dec ${sign}${Math.abs(clampedDec).toFixed(1)}°`;
}

async function initHeroConstellationCanvas() {
  const canvas = document.getElementById('hero-sky-canvas');
  if (!canvas) return;
  const ctx = canvas.getContext('2d');

  const eyebrowEl = document.getElementById('hero-readout-eyebrow');
  const labelEl = document.getElementById('hero-constellation-label');
  const coordsEl = document.getElementById('hero-coords-label');
  const slewStatusEl = document.getElementById('hero-slew-status');
  const resetStarBtn = document.getElementById('btn-reset-star-lock');
  const pillsEl = document.getElementById('hero-constellation-pills');
  const orbitBtn = document.getElementById('btn-toggle-orbit');
  const gridBtn = document.getElementById('btn-toggle-grid');

  let allConstellations = [];
  try {
    const resp = await fetch('/api/constellations');
    if (resp.ok) {
      const data = await resp.json();
      allConstellations = data.constellations || [];
    }
  } catch (err) {
    console.warn('Could not load constellations for hero dome:', err);
  }

  if (!allConstellations.length) return;
  const featuredConstellations = allConstellations.slice(0, 6);

  // Build 420 deep-field + Milky Way galactic plane stars in RA/Dec
  const galacticBandStars = Array.from({ length: 420 }, (_, i) => {
    const isBand = i < 250;
    const ra = Math.random() * 360;
    // Sinusoidal galactic inclination (~62 deg) so the Milky Way sweeps diagonally across sky
    const bandCenterDec = 58 * Math.sin((ra - 280) * DEG2RAD);
    const dec = isBand
      ? Math.max(-88, Math.min(88, bandCenterDec + (Math.random() - 0.5) * 26))
      : Math.asin(Math.random() * 2 - 1) / DEG2RAD;
    const hues = ['186, 230, 253', '248, 250, 252', '244, 217, 152', '196, 181, 253'];
    return {
      ra,
      dec,
      r: isBand ? Math.random() * 1.15 + 0.3 : Math.random() * 1.45 + 0.35,
      a: isBand ? Math.random() * 0.55 + 0.18 : Math.random() * 0.45 + 0.14,
      phase: Math.random() * Math.PI * 2,
      rgb: hues[Math.floor(Math.random() * hues.length)],
    };
  });

  let activeIdx = 0;
  let viewRa = featuredConstellations[0].center_ra_deg ?? 83.8;
  let viewDec = featuredConstellations[0].center_dec_deg ?? 5.4;
  let targetRa = viewRa;
  let targetDec = viewDec;
  let autoOrbit = !reducedMotion();
  let showGrid = true;
  let slewing = false;
  let lockedStar = null;
  let switchStartedAt = performance.now();

  let dragging = false;
  let dragMoved = false;
  let dragLast = { x: 0, y: 0 };
  let velRa = 0;
  let velDec = 0;
  let pointer = { x: -9999, y: -9999, inside: false };
  let clickWaves = [];

  function updateReadout() {
    if (lockedStar) {
      if (eyebrowEl) eyebrowEl.textContent = 'Locked Star Telemetry';
      if (labelEl) labelEl.textContent = `${lockedStar.name}${lockedStar.bayer ? ` · ${lockedStar.bayer}` : ''}`;
      if (coordsEl) {
        const magStr = lockedStar.mag != null ? ` · mag ${lockedStar.mag.toFixed(2)}` : '';
        coordsEl.textContent = `${formatRaDec(lockedStar.ra_deg, lockedStar.dec_deg)}${magStr}`;
      }
      if (resetStarBtn) resetStarBtn.classList.remove('hidden');
      return;
    }

    const c = featuredConstellations[activeIdx];
    if (eyebrowEl) eyebrowEl.textContent = 'Featured Constellation';
    if (labelEl) labelEl.textContent = `${c.name} (${c.iau_code})`;
    if (coordsEl) {
      const prefix = c.english_meaning ? `${c.english_meaning} · ` : '';
      coordsEl.textContent = `${prefix}${formatRaDec(c.center_ra_deg || 0, c.center_dec_deg || 0)}`;
    }
    if (resetStarBtn) resetStarBtn.classList.add('hidden');
  }

  function selectConstellation(idx) {
    activeIdx = ((idx % featuredConstellations.length) + featuredConstellations.length) % featuredConstellations.length;
    const c = featuredConstellations[activeIdx];
    targetRa = c.center_ra_deg ?? 0;
    targetDec = c.center_dec_deg ?? 0;
    slewing = true;
    lockedStar = null;
    velRa = 0;
    velDec = 0;
    switchStartedAt = performance.now();

    if (pillsEl) {
      pillsEl.querySelectorAll('.sky-pill').forEach((btn, bIdx) => {
        btn.classList.toggle('active', bIdx === activeIdx);
      });
    }
    updateReadout();
  }

  if (pillsEl) {
    pillsEl.innerHTML = featuredConstellations
      .map(
        (c, i) =>
          `<button type="button" class="sky-pill ${i === 0 ? 'active' : ''}" data-idx="${i}">${c.iau_code} · ${c.name}</button>`
      )
      .join('');
    pillsEl.querySelectorAll('.sky-pill').forEach((btn) => {
      btn.addEventListener('click', () => {
        selectConstellation(Number(btn.dataset.idx));
      });
    });
  }

  if (orbitBtn) {
    orbitBtn.classList.toggle('active', autoOrbit);
    orbitBtn.addEventListener('click', () => {
      autoOrbit = !autoOrbit;
      orbitBtn.classList.toggle('active', autoOrbit);
      orbitBtn.textContent = autoOrbit ? '⟳ Auto-Orbit' : '⏸ Paused';
    });
  }

  if (gridBtn) {
    gridBtn.addEventListener('click', () => {
      showGrid = !showGrid;
      gridBtn.classList.toggle('active', showGrid);
    });
  }

  if (resetStarBtn) {
    resetStarBtn.addEventListener('click', () => {
      lockedStar = null;
      updateReadout();
    });
  }

  updateReadout();

  // Track latest projected stars on front hemisphere for hover & click
  let interactiveStars = [];

  canvas.addEventListener('pointerdown', (e) => {
    dragging = true;
    dragMoved = false;
    slewing = false;
    dragLast = { x: e.clientX, y: e.clientY };
    velRa = 0;
    velDec = 0;
    canvas.setPointerCapture?.(e.pointerId);
  });

  canvas.addEventListener('pointermove', (e) => {
    const rect = canvas.getBoundingClientRect();
    pointer.x = e.clientX - rect.left;
    pointer.y = e.clientY - rect.top;
    pointer.inside = true;

    if (dragging) {
      const dx = e.clientX - dragLast.x;
      const dy = e.clientY - dragLast.y;
      if (Math.hypot(dx, dy) > 3) dragMoved = true;
      dragLast = { x: e.clientX, y: e.clientY };

      const sensitivity = 0.28;
      velRa = dx * sensitivity;
      velDec = dy * sensitivity;
      viewRa = (viewRa + velRa + 360) % 360;
      viewDec = Math.max(-78, Math.min(78, viewDec + velDec));
    }
  });

  canvas.addEventListener('pointerup', (e) => {
    if (!dragging) return;
    dragging = false;
    canvas.releasePointerCapture?.(e.pointerId);

    // If user clicked (did not drag), test if they clicked a star
    if (!dragMoved) {
      const rect = canvas.getBoundingClientRect();
      const px = e.clientX - rect.left;
      const py = e.clientY - rect.top;
      let hit = null;
      let best = 24;
      for (const st of interactiveStars) {
        const d = Math.hypot(px - st.x, py - st.y);
        if (d < best) {
          best = d;
          hit = st;
        }
      }
      if (hit) {
        lockedStar = hit;
        clickWaves.push({ x: hit.x, y: hit.y, r: 5, life: 1.0 });
        updateReadout();
      } else {
        clickWaves.push({ x: px, y: py, r: 4, life: 0.75 });
      }
    }
  });

  canvas.addEventListener('pointerleave', () => {
    pointer.inside = false;
    dragging = false;
  });

  function resizeCanvas() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const rect = canvas.getBoundingClientRect();
    canvas.width = Math.max(1, Math.floor(rect.width * dpr));
    canvas.height = Math.max(1, Math.floor(rect.height * dpr));
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  resizeCanvas();
  window.addEventListener('resize', resizeCanvas);
  if (typeof ResizeObserver !== 'undefined') {
    const heroObs = new ResizeObserver(() => resizeCanvas());
    heroObs.observe(canvas);
  }

  function renderFrame(now) {
    const rect = canvas.getBoundingClientRect();
    const w = rect.width;
    const h = rect.height;
    ctx.clearRect(0, 0, w, h);

    const timeSec = now * 0.001;
    const reduce = reducedMotion();

    // Update 3D Celestial Sphere rotation / slew
    if (!reduce) {
      if (slewing) {
        const dRa = shortestRaDelta(targetRa, viewRa);
        const dDec = targetDec - viewDec;
        viewRa = (viewRa + dRa * 0.085 + 360) % 360;
        viewDec += dDec * 0.085;
        if (Math.abs(dRa) < 0.25 && Math.abs(dDec) < 0.25) {
          viewRa = ((targetRa % 360) + 360) % 360;
          viewDec = targetDec;
          slewing = false;
        }
      } else if (!dragging) {
        // Apply inertial decay after drag
        if (Math.abs(velRa) > 0.01 || Math.abs(velDec) > 0.01) {
          viewRa = (viewRa + velRa + 360) % 360;
          viewDec = Math.max(-78, Math.min(78, viewDec + velDec));
          velRa *= 0.93;
          velDec *= 0.93;
        } else if (autoOrbit) {
          viewRa = (viewRa + 0.045) % 360;
        }
      }
    }

    if (slewStatusEl) {
      const modeLabel = dragging
        ? 'MANUAL ORBIT SLEW'
        : slewing
        ? 'SLEWING TO TARGET...'
        : autoOrbit
        ? 'SIDEREAL DRIFT ACTIVE'
        : 'TARGET LOCKED';
      slewStatusEl.textContent = `${modeLabel} · BORESIGHT ${formatRaDec(viewRa, viewDec)}`;
    }

    // Measure live DOM boxes so the 3D globe fits cleanly in Desktop, Portrait Mobile, and Landscape Mobile
    let cx = w * 0.72;
    let cy = h * 0.45;
    let sphereR = Math.min(w, h) * 0.34;
    const edEl = document.querySelector('.hero-editorial');
    const hudEl = document.querySelector('.hero-right-hud');
    const ctrlEl = document.querySelector('.sky-dome-controls');
    const stageEl = document.querySelector('.sky-globe-stage');
    const readoutEl = document.querySelector('.sky-target-readout');

    const edRect = edEl?.getBoundingClientRect();
    const hudRect = hudEl?.getBoundingClientRect();
    const stageRect = stageEl?.getBoundingClientRect();
    const stageVisible = !!(stageRect && stageRect.height > 20);
    const isTwoColumn = !!(edRect && hudRect && !stageVisible && hudRect.left > edRect.left + 80);

    if (stageVisible) {
      // Portrait mobile: dedicated unobstructed circular arena between controls and telemetry readout
      const availTop = stageRect.top - rect.top + 6;
      const availBottom = stageRect.bottom - rect.top - 6;
      const availH = Math.max(160, availBottom - availTop);
      cx = w * 0.5;
      cy = availTop + availH * 0.5;
      // 1.18 accounts for exterior ecliptic ellipse + halo glow so nothing touches edges
      sphereR = Math.max(76, Math.min((w - 28) * 0.5 / 1.18, availH * 0.5 / 1.14));
    } else if (isTwoColumn && edRect) {
      // Desktop OR Mobile Landscape side-by-side cockpit
      const ctrlRect = ctrlEl?.getBoundingClientRect();
      const readRect = readoutEl?.getBoundingClientRect();
      const availLeft = Math.max(w * 0.44, edRect.right - rect.left + 16);
      const availRight = rect.width - 12;
      const availTop = ctrlRect ? Math.max(8, ctrlRect.bottom - rect.top + 8) : 12;
      const availBottom = readRect ? Math.min(rect.height - 10, readRect.top - rect.top - 8) : rect.height - 24;
      const availW = Math.max(180, availRight - availLeft);
      const availH = Math.max(130, availBottom - availTop);
      const isCompactLandscape = rect.height < 520;
      cx = availLeft + availW * 0.51;
      cy = availTop + availH * (isCompactLandscape ? 0.5 : 0.53);
      const minR = isCompactLandscape ? 60 : 125;
      sphereR = Math.max(minR, Math.min(availW * 0.42, availH * 0.44));
    } else if (ctrlEl && readoutEl) {
      const ctrlRect = ctrlEl.getBoundingClientRect();
      const readRect = readoutEl.getBoundingClientRect();
      const availTop = ctrlRect.bottom - rect.top + 12;
      const availBottom = readRect.top - rect.top - 12;
      const availH = Math.max(160, availBottom - availTop);
      cx = w * 0.5;
      cy = availTop + availH * 0.5;
      sphereR = Math.max(80, Math.min((w - 28) * 0.4, availH * 0.42));
    }

    // 1. Deep-space sphere halo & atmospheric Fresnel limb
    const breath = reduce ? 1 : 0.92 + 0.12 * Math.sin(timeSec * 0.8);
    const sphereGlow = ctx.createRadialGradient(cx, cy, sphereR * 0.15, cx, cy, sphereR * 1.18);
    sphereGlow.addColorStop(0, `rgba(99, 102, 241, ${(0.12 * breath).toFixed(3)})`);
    sphereGlow.addColorStop(0.55, `rgba(14, 165, 233, ${(0.075 * breath).toFixed(3)})`);
    sphereGlow.addColorStop(0.88, `rgba(232, 196, 118, ${(0.09 * breath).toFixed(3)})`);
    sphereGlow.addColorStop(1, 'rgba(2, 4, 10, 0)');
    ctx.beginPath();
    ctx.arc(cx, cy, sphereR * 1.18, 0, Math.PI * 2);
    ctx.fillStyle = sphereGlow;
    ctx.fill();

    // Inner deep navy sphere backdrop
    const innerOrb = ctx.createRadialGradient(cx - sphereR * 0.24, cy - sphereR * 0.24, 0, cx, cy, sphereR);
    innerOrb.addColorStop(0, 'rgba(15, 25, 54, 0.36)');
    innerOrb.addColorStop(0.7, 'rgba(4, 9, 24, 0.48)');
    innerOrb.addColorStop(1, 'rgba(2, 4, 12, 0.72)');
    ctx.beginPath();
    ctx.arc(cx, cy, sphereR, 0, Math.PI * 2);
    ctx.fillStyle = innerOrb;
    ctx.fill();

    // Crisp outer rim + rotating graduation ticks
    ctx.beginPath();
    ctx.arc(cx, cy, sphereR, 0, Math.PI * 2);
    ctx.strokeStyle = 'rgba(232, 196, 118, 0.34)';
    ctx.lineWidth = 1.25;
    ctx.stroke();

    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(reduce ? 0 : timeSec * 0.045);
    for (let i = 0; i < 72; i++) {
      const ang = (i / 72) * Math.PI * 2;
      const major = i % 6 === 0;
      const r0 = sphereR * (major ? 1.0 : 1.015);
      const r1 = sphereR * (major ? 1.05 : 1.03);
      ctx.beginPath();
      ctx.moveTo(Math.cos(ang) * r0, Math.sin(ang) * r0);
      ctx.lineTo(Math.cos(ang) * r1, Math.sin(ang) * r1);
      ctx.strokeStyle = major ? 'rgba(232, 196, 118, 0.5)' : 'rgba(148, 163, 184, 0.22)';
      ctx.lineWidth = major ? 1.2 : 0.75;
      ctx.stroke();
    }
    ctx.restore();

    // 2. Real 3D Spherical RA/Dec Wireframe Graticule
    if (showGrid) {
      ctx.save();
      // Parallels of Declination (-60, -30, 0 equator, +30, +60)
      [-60, -30, 0, 30, 60].forEach((decLine) => {
        const isEquator = decLine === 0;
        let prev = null;
        for (let raStep = 0; raStep <= 360; raStep += 8) {
          const pt = projectSphere3D(raStep, decLine, viewRa, viewDec, cx, cy, sphereR);
          if (prev) {
            const front = pt.z > 0 && prev.z > 0;
            ctx.beginPath();
            ctx.moveTo(prev.x, prev.y);
            ctx.lineTo(pt.x, pt.y);
            ctx.strokeStyle = isEquator
              ? `rgba(232, 196, 118, ${front ? 0.24 : 0.045})`
              : `rgba(148, 163, 184, ${front ? 0.13 : 0.03})`;
            ctx.lineWidth = isEquator ? 1.0 : 0.65;
            ctx.stroke();
          }
          prev = pt;
        }
      });

      // Meridians of Right Ascension every 30 deg
      for (let raLine = 0; raLine < 360; raLine += 30) {
        let prev = null;
        for (let decStep = -84; decStep <= 84; decStep += 8) {
          const pt = projectSphere3D(raLine, decStep, viewRa, viewDec, cx, cy, sphereR);
          if (prev) {
            const front = pt.z > 0 && prev.z > 0;
            ctx.beginPath();
            ctx.moveTo(prev.x, prev.y);
            ctx.lineTo(pt.x, pt.y);
            ctx.strokeStyle = `rgba(125, 211, 252, ${front ? 0.11 : 0.025})`;
            ctx.lineWidth = 0.65;
            ctx.stroke();
          }
          prev = pt;
        }
      }
      ctx.restore();
    }

    // 3. Rotating Astrometric Radar Sweep inside Sphere
    const sweepAngle = timeSec * 0.55;
    if (!reduce) {
      ctx.save();
      ctx.translate(cx, cy);
      ctx.rotate(sweepAngle);
      const sweepGrad = ctx.createRadialGradient(0, 0, 0, 0, 0, sphereR);
      sweepGrad.addColorStop(0, 'rgba(125, 211, 252, 0.01)');
      sweepGrad.addColorStop(0.65, 'rgba(125, 211, 252, 0.065)');
      sweepGrad.addColorStop(1, 'rgba(232, 196, 118, 0.18)');
      ctx.beginPath();
      ctx.moveTo(0, 0);
      ctx.arc(0, 0, sphereR, -0.35, 0);
      ctx.closePath();
      ctx.fillStyle = sweepGrad;
      ctx.fill();

      ctx.beginPath();
      ctx.moveTo(0, 0);
      ctx.lineTo(sphereR, 0);
      ctx.strokeStyle = 'rgba(232, 196, 118, 0.36)';
      ctx.lineWidth = 1.05;
      ctx.stroke();
      ctx.restore();
    }

    // 4. Tilted Exterior Ecliptic Rings with Orbiting Comet Nodes
    ctx.save();
    ctx.translate(cx, cy);
    ctx.rotate(-0.26);
    const rx1 = sphereR * 1.12;
    const ry1 = sphereR * 0.36;
    ctx.beginPath();
    ctx.ellipse(0, 0, rx1, ry1, 0, 0, Math.PI * 2);
    ctx.strokeStyle = 'rgba(125, 211, 252, 0.20)';
    ctx.lineWidth = 0.9;
    ctx.stroke();
    if (!reduce) {
      drawOrbitNodeWithTrail(ctx, rx1, ry1, timeSec * 0.42, 1, '232, 196, 118', 3.4);
      drawOrbitNodeWithTrail(ctx, rx1, ry1, timeSec * 0.42 + Math.PI, 1, '125, 211, 252', 2.6);
    }
    ctx.restore();

    // 5. Render 3D Milky Way Deep-Field Stars
    for (const st of galacticBandStars) {
      const p = projectSphere3D(st.ra, st.dec, viewRa, viewDec, cx, cy, sphereR * 0.96);
      const twinkle = reduce ? 1 : 0.72 + 0.28 * Math.sin(timeSec * 2.1 + st.phase);
      const depthFade = p.z > 0 ? 0.4 + 0.6 * p.z : 0.12;
      ctx.beginPath();
      ctx.arc(p.x, p.y, st.r * (p.z > 0 ? 1 : 0.72), 0, Math.PI * 2);
      ctx.fillStyle = `rgba(${st.rgb}, ${(st.a * twinkle * depthFade).toFixed(3)})`;
      ctx.fill();
    }

    // 6. Render ALL Constellations on the 3D Celestial Sphere
    const activeIau = featuredConstellations[activeIdx]?.iau_code;
    const elapsed = now - switchStartedAt;
    const rawProgress = reduce ? 1 : Math.min(1, elapsed / 750);
    const lineProgress = 1 - Math.pow(1 - rawProgress, 3);
    interactiveStars = [];

    allConstellations.forEach((c) => {
      const isActive = c.iau_code === activeIau;
      const stars = c.key_stars || [];
      const lines = c.lines || [];

      const ptsByHip = new Map();
      let frontCount = 0;
      for (const st of stars) {
        const p = projectSphere3D(st.ra_deg, st.dec_deg, viewRa, viewDec, cx, cy, sphereR * 0.95);
        const entry = { ...st, x: p.x, y: p.y, z: p.z, iau_code: c.iau_code };
        ptsByHip.set(st.hip, entry);
        if (p.z > 0.08) {
          frontCount++;
          interactiveStars.push(entry);
        }
      }

      if (frontCount === 0 && !isActive) return;

      // Constellation Lines
      ctx.save();
      ctx.lineCap = 'round';
      lines.forEach(([h1, h2], segIdx) => {
        const a = ptsByHip.get(h1);
        const b = ptsByHip.get(h2);
        if (!a || !b) return;
        const avgZ = (a.z + b.z) * 0.5;
        if (!isActive && avgZ < 0.05) return;

        let segProgress = 1;
        if (isActive) {
          segProgress = Math.max(0, Math.min(1, lineProgress * lines.length - segIdx));
          if (segProgress <= 0) return;
        }
        const ex = a.x + (b.x - a.x) * segProgress;
        const ey = a.y + (b.y - a.y) * segProgress;

        if (isActive) {
          ctx.beginPath();
          ctx.moveTo(a.x, a.y);
          ctx.lineTo(ex, ey);
          ctx.strokeStyle = 'rgba(125, 211, 252, 0.24)';
          ctx.lineWidth = 4.6;
          ctx.stroke();

          ctx.beginPath();
          ctx.moveTo(a.x, a.y);
          ctx.lineTo(ex, ey);
          ctx.strokeStyle = 'rgba(232, 196, 118, 0.78)';
          ctx.lineWidth = 1.45;
          ctx.stroke();

          if (!reduce && segProgress >= 0.99) {
            const pt = (timeSec * 0.55 + segIdx * 0.27) % 1;
            const px = a.x + (b.x - a.x) * pt;
            const py = a.y + (b.y - a.y) * pt;
            const pg = ctx.createRadialGradient(px, py, 0, px, py, 6);
            pg.addColorStop(0, 'rgba(255,255,255,0.96)');
            pg.addColorStop(0.5, 'rgba(125,211,252,0.72)');
            pg.addColorStop(1, 'rgba(125,211,252,0)');
            ctx.beginPath();
            ctx.arc(px, py, 6, 0, Math.PI * 2);
            ctx.fillStyle = pg;
            ctx.fill();
          }
        } else {
          const fade = Math.min(0.32, Math.max(0.05, avgZ * 0.34));
          ctx.beginPath();
          ctx.moveTo(a.x, a.y);
          ctx.lineTo(ex, ey);
          ctx.strokeStyle = `rgba(125, 211, 252, ${fade.toFixed(3)})`;
          ctx.lineWidth = 0.85;
          ctx.stroke();
        }
      });
      ctx.restore();

      // Constellation Label for non-active front constellations
      if (!isActive && frontCount > 1) {
        const cp = projectSphere3D(c.center_ra_deg, c.center_dec_deg, viewRa, viewDec, cx, cy, sphereR * 0.95);
        if (cp.z > 0.35) {
          ctx.save();
          ctx.font = '500 9.5px "IBM Plex Mono", monospace';
          ctx.fillStyle = `rgba(125, 211, 252, ${Math.min(0.45, cp.z * 0.45).toFixed(3)})`;
          ctx.fillText(c.iau_code, cp.x + 6, cp.y - 4);
          ctx.restore();
        }
      }
    });

    // Hover star detection
    let hoveredStar = null;
    if (pointer.inside) {
      let bestDist = 30;
      for (const st of interactiveStars) {
        const d = Math.hypot(pointer.x - st.x, pointer.y - st.y);
        if (d < bestDist) {
          bestDist = d;
          hoveredStar = st;
        }
      }
      canvas.style.cursor = dragging ? 'grabbing' : hoveredStar ? 'pointer' : 'grab';
    }

    // Draw stars + spikes + ripples
    for (const st of interactiveStars) {
      const isActiveConst = st.iau_code === activeIau;
      const isLocked = lockedStar && lockedStar.hip === st.hip;
      const isHover = hoveredStar && hoveredStar.hip === st.hip;
      const magFactor = Math.max(1.2, 4.1 - (st.mag ?? 2.6) * 0.68) * (isActiveConst ? 1.08 : 0.72);
      const isWarm = (st.bayer || '').includes('Alpha') || (st.mag ?? 3) < 0.7;

      let sweepBoost = 0;
      if (!reduce && isActiveConst) {
        const starAng = Math.atan2(st.y - cy, st.x - cx);
        let diff = (sweepAngle - starAng) % (Math.PI * 2);
        if (diff < 0) diff += Math.PI * 2;
        if (diff < 0.55) sweepBoost = 1 - diff / 0.55;
      }

      if (isActiveConst && !reduce && ((st.bayer || '').includes('Alpha') || (st.bayer || '').includes('Beta'))) {
        const rp = (timeSec * 0.55 + (st.hip % 7) * 0.13) % 1;
        ctx.beginPath();
        ctx.arc(st.x, st.y, 5 + rp * 20, 0, Math.PI * 2);
        ctx.strokeStyle = isWarm
          ? `rgba(232, 196, 118, ${((1 - rp) * 0.36).toFixed(3)})`
          : `rgba(125, 211, 252, ${((1 - rp) * 0.32).toFixed(3)})`;
        ctx.lineWidth = 0.9;
        ctx.stroke();
      }

      const alpha = isActiveConst ? 0.96 : Math.min(0.75, 0.25 + st.z * 0.55);
      drawDiffractionSpike(ctx, st.x, st.y, magFactor, alpha, isWarm, sweepBoost);

      if ((isActiveConst && (st.bayer || '').match(/^(Alpha|Beta)\b/)) || isHover || isLocked) {
        ctx.save();
        ctx.font = '500 10.5px "IBM Plex Mono", monospace';
        ctx.fillStyle = isHover || isLocked ? '#e8c476' : 'rgba(241, 245, 249, 0.88)';
        ctx.fillText(st.name, st.x + 10, st.y - 6);
        ctx.restore();
      }

      if (isHover || isLocked) {
        const ringR = isLocked ? 15 : 12;
        ctx.save();
        ctx.translate(st.x, st.y);
        ctx.rotate(reduce ? 0 : timeSec * 1.6);
        ctx.beginPath();
        ctx.arc(0, 0, ringR, 0, Math.PI * 2);
        ctx.strokeStyle = isLocked ? '#e8c476' : 'rgba(125, 211, 252, 0.9)';
        ctx.lineWidth = 1.25;
        ctx.setLineDash([4, 4]);
        ctx.stroke();
        ctx.setLineDash([]);
        ctx.restore();
      }
    }

    // Draw crisp floating star name callout pill when hovering a star
    if (hoveredStar) {
      const title = hoveredStar.name || 'Star';
      const magStr = hoveredStar.mag != null ? `mag ${Number(hoveredStar.mag).toFixed(2)}` : '';
      const sub = [hoveredStar.bayer || hoveredStar.iau_code, magStr].filter(Boolean).join(' · ');

      ctx.save();
      ctx.font = '600 12px "Plus Jakarta Sans", sans-serif';
      const w1 = ctx.measureText(title).width;
      ctx.font = '500 10px "IBM Plex Mono", monospace';
      const w2 = sub ? ctx.measureText(sub).width : 0;

      const boxW = Math.max(w1, w2) + 28;
      const boxH = sub ? 44 : 28;
      const rawX = hoveredStar.x + 14;
      const rawY = hoveredStar.y - boxH - 10;
      const bx = Math.max(10, Math.min(w - boxW - 10, rawX + boxW > w - 10 ? hoveredStar.x - boxW - 14 : rawX));
      const by = Math.max(10, rawY < 10 ? hoveredStar.y + 16 : rawY);

      ctx.fillStyle = 'rgba(4, 9, 24, 0.94)';
      ctx.strokeStyle = 'rgba(232, 196, 118, 0.85)';
      ctx.lineWidth = 1.15;
      ctx.beginPath();
      ctx.roundRect(bx, by, boxW, boxH, 6);
      ctx.fill();
      ctx.stroke();

      // Gold star marker dot inside tooltip
      ctx.beginPath();
      ctx.arc(bx + 11, by + 14, 2.8, 0, Math.PI * 2);
      ctx.fillStyle = '#e8c476';
      ctx.fill();

      ctx.font = '600 12px "Plus Jakarta Sans", sans-serif';
      ctx.fillStyle = '#f8fafc';
      ctx.fillText(title, bx + 19, by + 18);

      if (sub) {
        ctx.font = '500 10px "IBM Plex Mono", monospace';
        ctx.fillStyle = '#7dd3fc';
        ctx.fillText(sub, bx + 19, by + 34);
      }
      ctx.restore();
    }

    // Expanding click shockwaves
    for (let i = clickWaves.length - 1; i >= 0; i--) {
      const wv = clickWaves[i];
      wv.r += 2.6;
      wv.life -= 0.032;
      if (wv.life <= 0) {
        clickWaves.splice(i, 1);
        continue;
      }
      ctx.beginPath();
      ctx.arc(wv.x, wv.y, wv.r, 0, Math.PI * 2);
      ctx.strokeStyle = `rgba(232, 196, 118, ${(wv.life * 0.7).toFixed(3)})`;
      ctx.lineWidth = 1.3;
      ctx.stroke();
    }

    if (!reduce) {
      requestAnimationFrame(renderFrame);
    }
  }

  requestAnimationFrame(renderFrame);
}

/* ====== Interactive Spectral Class Observatory (Plasma Star Simulator + Gold DB Matches) ====== */
const SPECTRAL_PROFILES = {
  O: { title: 'CLASS O · BLUE SUPERGIANT', temp: '33,000 K', color: 'Electric Blue', lum: '30,000 – 1M L☉', radiusScale: 1.18, rgbCore: [224, 242, 255], rgbRim: [59, 130, 246], rgbCorona: [96, 165, 250] },
  B: { title: 'CLASS B · BLUE-WHITE GIANT', temp: '18,000 K', color: 'Blue-White', lum: '800 – 25k L☉', radiusScale: 1.05, rgbCore: [239, 246, 255], rgbRim: [96, 165, 250], rgbCorona: [147, 197, 253] },
  A: { title: 'CLASS A · LUMINOUS WHITE STAR', temp: '9,200 K', color: 'Crisp White', lum: '20 – 80 L☉', radiusScale: 0.92, rgbCore: [255, 255, 255], rgbRim: [186, 230, 253], rgbCorona: [125, 211, 252] },
  F: { title: 'CLASS F · YELLOW-WHITE DWARF', temp: '6,800 K', color: 'Ivory Gold', lum: '2 – 8 L☉', radiusScale: 0.84, rgbCore: [255, 253, 235], rgbRim: [253, 230, 138], rgbCorona: [250, 204, 21] },
  G: { title: 'CLASS G · SOLAR-TYPE STAR', temp: '5,780 K', color: 'Golden Yellow', lum: '0.7 – 1.5 L☉', radiusScale: 0.78, rgbCore: [255, 250, 210], rgbRim: [250, 204, 21], rgbCorona: [245, 158, 11] },
  K: { title: 'CLASS K · ORANGE DWARF / GIANT', temp: '4,400 K', color: 'Amber Orange', lum: '0.1 – 0.6 L☉', radiusScale: 0.72, rgbCore: [255, 237, 213], rgbRim: [249, 115, 22], rgbCorona: [234, 88, 12] },
  M: { title: 'CLASS M · CRIMSON GIANT / DWARF', temp: '3,150 K', color: 'Deep Crimson', lum: '0.001 – 40k L☉', radiusScale: 1.12, rgbCore: [254, 215, 170], rgbRim: [239, 68, 68], rgbCorona: [185, 28, 28] },
};

async function initSpectralForge() {
  const canvas = document.getElementById('spectral-star-canvas');
  const tabsEl = document.getElementById('spectral-class-tabs');
  const matchesEl = document.getElementById('spectral-star-matches');
  if (!canvas || !tabsEl) return;

  const ctx = canvas.getContext('2d');
  const hudClass = document.getElementById('spectral-hud-class');
  const hudKelvin = document.getElementById('spectral-hud-kelvin');
  const tempVal = document.getElementById('spectral-temp-val');
  const colorVal = document.getElementById('spectral-color-val');
  const lumVal = document.getElementById('spectral-lum-val');

  let activeClass = 'B';
  const cache = new Map();

  // Smoothly interpolated visual parameters
  let curRadius = SPECTRAL_PROFILES.B.radiusScale;
  let curCore = [...SPECTRAL_PROFILES.B.rgbCore];
  let curRim = [...SPECTRAL_PROFILES.B.rgbRim];
  let curCorona = [...SPECTRAL_PROFILES.B.rgbCorona];

  async function loadRealStarsForClass(spec) {
    if (!matchesEl) return;
    if (cache.has(spec)) {
      renderStarChips(cache.get(spec));
      return;
    }
    matchesEl.innerHTML = `<div class="mono" style="font-size:0.74rem;color:var(--text-muted);">Querying Class ${spec} stars...</div>`;
    try {
      const resp = await fetch(`/api/explorer/stars?spectral_class=${encodeURIComponent(spec)}&page_size=4`);
      if (!resp.ok) throw new Error('HTTP ' + resp.status);
      const data = await resp.json();
      const items = data.items || [];
      cache.set(spec, items);
      renderStarChips(items);
    } catch {
      matchesEl.innerHTML = `<div class="mono" style="font-size:0.74rem;color:var(--text-muted);">Open Star Explorer to inspect Class ${spec} stars.</div>`;
    }
  }

  function renderStarChips(items) {
    if (!matchesEl) return;
    if (!items.length) {
      matchesEl.innerHTML = `<div class="mono" style="font-size:0.74rem;color:var(--text-muted);">No bright catalogued matches in current filter.</div>`;
      return;
    }
    matchesEl.innerHTML = items
      .map((st) => {
        const name = st.canonical_name || st.primary_source_id || `Star #${st.star_id}`;
        const mag = st.apparent_mag != null ? `mag ${Number(st.apparent_mag).toFixed(2)}` : 'mag —';
        const specType = st.spectral_type || st.spectral_class || activeClass;
        const dist = st.distance_ly != null ? `${Math.round(st.distance_ly).toLocaleString()} ly` : '';
        return `
          <a class="spectral-star-chip" href="/pages/star-explorer.html?star_id=${encodeURIComponent(st.star_id)}&search=${encodeURIComponent(name)}">
            <div>
              <div style="font-weight:600;font-size:0.86rem;color:#f8fafc;">${escapeHtml(name)}</div>
              <div class="mono" style="font-size:0.66rem;color:var(--text-muted);">${escapeHtml(specType)}${dist ? ` · ${dist}` : ''}</div>
            </div>
            <span class="mono" style="font-size:0.72rem;color:var(--accent-starlight);">${mag}</span>
          </a>
        `;
      })
      .join('');
  }

  function selectClass(spec) {
    if (!SPECTRAL_PROFILES[spec]) return;
    activeClass = spec;
    const p = SPECTRAL_PROFILES[spec];
    if (hudClass) hudClass.textContent = p.title;
    if (hudKelvin) hudKelvin.textContent = `~${p.temp}`;
    if (tempVal) tempVal.textContent = p.temp;
    if (colorVal) colorVal.textContent = p.color;
    if (lumVal) lumVal.textContent = p.lum;

    tabsEl.querySelectorAll('.spectral-pill').forEach((btn) => {
      btn.classList.toggle('active', btn.dataset.spec === spec);
    });
    loadRealStarsForClass(spec);
  }

  tabsEl.querySelectorAll('.spectral-pill').forEach((btn) => {
    btn.addEventListener('click', () => selectClass(btn.dataset.spec));
  });

  function resize() {
    const dpr = Math.min(window.devicePixelRatio || 1, 2);
    const rect = canvas.getBoundingClientRect();
    canvas.width = Math.max(1, Math.floor(rect.width * dpr));
    canvas.height = Math.max(1, Math.floor(rect.height * dpr));
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  }

  resize();
  window.addEventListener('resize', resize);
  selectClass('B');

  function lerpArr(a, b, f) {
    for (let i = 0; i < 3; i++) a[i] += (b[i] - a[i]) * f;
  }

  function drawStar(now) {
    const rect = canvas.getBoundingClientRect();
    const w = rect.width;
    const h = rect.height;
    ctx.clearRect(0, 0, w, h);

    const reduce = reducedMotion();
    const target = SPECTRAL_PROFILES[activeClass];
    const t = now * 0.001;

    curRadius += (target.radiusScale - curRadius) * 0.08;
    lerpArr(curCore, target.rgbCore, 0.08);
    lerpArr(curRim, target.rgbRim, 0.08);
    lerpArr(curCorona, target.rgbCorona, 0.08);

    const coreStr = curCore.map((v) => Math.round(v)).join(',');
    const rimStr = curRim.map((v) => Math.round(v)).join(',');
    const coronaStr = curCorona.map((v) => Math.round(v)).join(',');

    const cx = w * 0.5;
    const cy = h * 0.44;
    const baseR = Math.min(w, h) * 0.22 * curRadius;
    const pulse = reduce ? 1 : 1 + 0.03 * Math.sin(t * 2.4);
    const r = baseR * pulse;

    // Outer plasma corona + radiation rings
    const outerGlow = ctx.createRadialGradient(cx, cy, r * 0.4, cx, cy, r * 3.1);
    outerGlow.addColorStop(0, `rgba(${coreStr}, 0.85)`);
    outerGlow.addColorStop(0.28, `rgba(${rimStr}, 0.42)`);
    outerGlow.addColorStop(0.62, `rgba(${coronaStr}, 0.14)`);
    outerGlow.addColorStop(1, 'rgba(2, 4, 10, 0)');
    ctx.beginPath();
    ctx.arc(cx, cy, r * 3.1, 0, Math.PI * 2);
    ctx.fillStyle = outerGlow;
    ctx.fill();

    // Animated expanding gravitational / luminosity pulse ring
    if (!reduce) {
      const wave = (t * 0.45) % 1;
      ctx.beginPath();
      ctx.arc(cx, cy, r * (1.1 + wave * 1.45), 0, Math.PI * 2);
      ctx.strokeStyle = `rgba(${coronaStr}, ${((1 - wave) * 0.34).toFixed(3)})`;
      ctx.lineWidth = 1.1;
      ctx.stroke();

      // Rotating solar prominence flare arcs
      ctx.save();
      ctx.translate(cx, cy);
      ctx.rotate(t * 0.22);
      for (let f = 0; f < 5; f++) {
        const ang = (f / 5) * Math.PI * 2 + Math.sin(t + f) * 0.15;
        ctx.beginPath();
        ctx.arc(Math.cos(ang) * r * 0.96, Math.sin(ang) * r * 0.96, r * 0.18, ang - 0.9, ang + 0.9);
        ctx.strokeStyle = `rgba(${coreStr}, 0.32)`;
        ctx.lineWidth = 1.6;
        ctx.stroke();
      }
      ctx.restore();
    }

    // 3D-shaded Photosphere Body
    const sphereGrad = ctx.createRadialGradient(cx - r * 0.28, cy - r * 0.28, r * 0.08, cx, cy, r);
    sphereGrad.addColorStop(0, '#ffffff');
    sphereGrad.addColorStop(0.45, `rgb(${coreStr})`);
    sphereGrad.addColorStop(0.86, `rgb(${rimStr})`);
    sphereGrad.addColorStop(1, `rgba(${coronaStr}, 0.92)`);
    ctx.beginPath();
    ctx.arc(cx, cy, r, 0, Math.PI * 2);
    ctx.fillStyle = sphereGrad;
    ctx.fill();

    // Soft Diffraction Cross-Glint
    ctx.save();
    const spike = r * 2.25;
    const hGrad = ctx.createLinearGradient(cx - spike, cy, cx + spike, cy);
    hGrad.addColorStop(0, 'rgba(255,255,255,0)');
    hGrad.addColorStop(0.5, `rgba(${coreStr}, 0.45)`);
    hGrad.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.strokeStyle = hGrad;
    ctx.lineWidth = 1.4;
    ctx.beginPath();
    ctx.moveTo(cx - spike, cy);
    ctx.lineTo(cx + spike, cy);
    ctx.stroke();
    ctx.restore();

    if (!reduce) {
      requestAnimationFrame(drawStar);
    }
  }

  requestAnimationFrame(drawStar);
}

document.addEventListener('DOMContentLoaded', () => {
  loadHeroMetrics();
  initMatrixSpotlights();
  initHeroConstellationCanvas();
  initSpectralForge();
});
