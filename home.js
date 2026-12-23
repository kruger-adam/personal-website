// The rink. Pucks are built from every [data-puck] project card on the page, so
// adding a card with a data-puck label adds a puck.
// Physics runs in (u, v): u along the length of the rink, v across it. On phones
// the rink stands upright, so u maps to y instead of x.
{
  const rink = document.getElementById('rink');
  const ice = rink.querySelector('.ice');
  const face = rink.querySelector('.face');
  const lamp = rink.querySelector('.lamp');
  const tally = document.getElementById('tally');
  const dialog = document.getElementById('card');
  const calm = matchMedia('(prefers-reduced-motion: reduce)');
  const WALL = 6; // kickplate thickness
  const HOMES = [[.2, .22], [.2, .78], [.31, .5], [.33, .16], [.33, .84], [.44, .13],
    [.8, .78], [.8, .22], [.69, .5], [.67, .84], [.67, .16], [.56, .87]];

  let L = 0, B = 0, r = 0, faceR = 0, corner = 0, mouth = 0, line = 0, depth = 0, tall = false;
  const xy = (u, v) => (tall ? [v, u] : [u, v]);

  const goalieArt = (color) => `<svg viewBox="-50 -50 100 100" width="100%" height="100%">
    <path d="M22 -46 L30 -42 L30 24 L22 24Z" fill="#c98b4a"/>
    <rect x="-8" y="-42" width="26" height="36" rx="9" fill="#fff" stroke="#0d1218" stroke-width="4"/>
    <rect x="-8" y="6" width="26" height="36" rx="9" fill="#fff" stroke="#0d1218" stroke-width="4"/>
    <ellipse cx="-10" cy="0" rx="20" ry="36" fill="${color}" stroke="#0d1218" stroke-width="4"/>
    <circle cx="-6" cy="0" r="15" fill="#fff" stroke="#0d1218" stroke-width="4"/>
    <path d="M4 -9v18M-1 -5h9M-1 5h9" stroke="#0d1218" stroke-width="2.5"/></svg>`;
  const goalies = [0, 1].map((end) => {
    const el = document.createElement('div');
    el.className = 'goalie';
    el.innerHTML = goalieArt(end ? '#c8102e' : '#0b3fa8');
    rink.insertBefore(el, lamp);
    return { el, end, u: 0, v: 0, t: end * 2 };
  });

  const pucks = [...document.querySelectorAll('[data-puck]')].map((card, i) => {
    const el = document.createElement('button');
    el.type = 'button';
    el.className = 'puck';
    el.textContent = card.dataset.puck;
    el.setAttribute('aria-label', `${card.querySelector('h4').textContent}: show project`);
    rink.insertBefore(el, lamp);
    return { el, card, home: HOMES[i % HOMES.length], u: 0, v: 0, du: 0, dv: 0, held: null, gone: false, scored: false };
  });

  const count = () => {
    const n = pucks.filter((p) => p.scored).length;
    if (n < pucks.length) { tally.textContent = `${n} of ${pucks.length} scored`; return; }
    tally.innerHTML = `${n}-0, a perfect season. <a href="https://82and0hockey.com" target="_blank" rel="noopener">Now try going 82-0</a>`;
  };

  function drawIce() {
    const [w, h] = xy(L, B);
    const seg = (u, color, width, inset = 0) => {
      const [x1, y1] = xy(u, inset), [x2, y2] = xy(u, B - inset);
      return `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" stroke="${color}" stroke-width="${width}"/>`;
    };
    const dot = (u, v, rad, attrs) => { const [x, y] = xy(u, v); return `<circle cx="${x}" cy="${y}" r="${rad}" ${attrs}/>`; };
    const red = '#c8102e', blue = '#0b3fa8', thin = `fill="none" stroke="${red}" stroke-width="3"`;
    let s = seg(line, red, 3) + seg(L - line, red, 3) + seg(L * .36, blue, 12) + seg(L * .64, blue, 12) + seg(L / 2, red, 12);
    for (const u of [.2, .8]) for (const v of [.25, .75]) s += dot(L * u, B * v, B * .16, thin) + dot(L * u, B * v, 7, `fill="${red}"`);
    for (const u of [.41, .59]) for (const v of [.25, .75]) s += dot(L * u, B * v, 7, `fill="${red}"`);
    for (const end of [0, 1]) {
      const U = (d) => (end ? L - line - d : line + d);
      const c = mouth / 2 + r * .35;
      const p = (d, v) => xy(U(d), B / 2 + v).join(' ');
      s += `<path d="M${p(0, -c)} L${p(r * .7, -c)} Q${p(r * 3, 0)} ${p(r * .7, c)} L${p(0, c)}Z" fill="#9fd4f2" stroke="${red}" stroke-width="3"/>`;
      s += `<path d="M${p(0, -mouth / 2)} L${p(-depth, -mouth / 2 + 8)} L${p(-depth, mouth / 2 - 8)} L${p(0, mouth / 2)}Z" fill="#fff" stroke="${red}" stroke-width="6" stroke-linejoin="round"/>`;
      for (let k = 1; k < 8; k++) { const v = -mouth / 2 + (mouth * k) / 8; s += `<path d="M${p(-3, v)} L${p(-depth + 3, v * .9)}" stroke="#9aa8b4" stroke-width="1.5"/>`; }
    }
    ice.setAttribute('viewBox', `0 0 ${w} ${h}`);
    ice.innerHTML = s;
  }

  function size() {
    const w = rink.clientWidth, h = rink.clientHeight, oldL = L, oldB = B;
    if (!w || !h) return;
    tall = h > w;
    L = tall ? h : w; B = tall ? w : h;
    r = Math.max(29, Math.min(42, B * .08));
    faceR = B * .2; corner = B * .28; mouth = r * 4.6; line = L * .085; depth = Math.min(line - WALL - 8, r * 1.2);
    for (const p of pucks) {
      p.u = oldL ? (p.u / oldL) * L : p.home[0] * L;
      p.v = oldB ? (p.v / oldB) * B : p.home[1] * B;
      p.el.style.width = p.el.style.height = `${r * 2}px`;
    }
    for (const g of goalies) g.el.style.width = g.el.style.height = `${r * 2.3}px`;
    face.style.width = face.style.height = `${faceR * 2}px`;
    drawIce(); moveGoalies(0); paint();
  }

  function moveGoalies(dt) {
    for (const g of goalies) {
      if (!calm.matches) g.t += dt * 1.5;
      g.u = g.end ? L - line - r * .95 : line + r * .95;
      g.v = B / 2 + Math.sin(g.t) * (mouth / 2 - r * .8);
    }
  }

  function paint() {
    for (const p of pucks) {
      const [x, y] = xy(p.u, p.v);
      p.el.style.transform = `translate(${x - r}px,${y - r}px)`;
    }
    for (const g of goalies) {
      const [x, y] = xy(g.u, g.v), half = r * 1.15;
      g.el.style.transform = `translate(${x - half}px,${y - half}px) rotate(${(g.end ? 180 : 0) + (tall ? 90 : 0)}deg)`;
    }
  }

  // Push a puck off a fixed point, reflecting it if it is moving inwards.
  function bounce(p, cu, cv, min, spring = .85) {
    const a = p.u - cu, b = p.v - cv, d = Math.hypot(a, b) || .01;
    if (d >= min) return;
    const nu = a / d, nv = b / d, into = p.du * nu + p.dv * nv;
    p.u = cu + nu * min; p.v = cv + nv * min;
    if (into < 0) { p.du -= (1 + spring) * into * nu; p.dv -= (1 + spring) * into * nv; }
  }

  function boards(p) {
    const lo = r + WALL;
    if (p.u < lo) { p.u = lo; p.du = Math.abs(p.du) * .8; }
    if (p.u > L - lo) { p.u = L - lo; p.du = -Math.abs(p.du) * .8; }
    if (p.v < lo) { p.v = lo; p.dv = Math.abs(p.dv) * .8; }
    if (p.v > B - lo) { p.v = B - lo; p.dv = -Math.abs(p.dv) * .8; }
    const cu = p.u < corner ? corner : p.u > L - corner ? L - corner : null;
    const cv = p.v < corner ? corner : p.v > B - corner ? B - corner : null;
    if (cu === null || cv === null) return;
    const a = p.u - cu, b = p.v - cv, d = Math.hypot(a, b), max = corner - lo;
    if (d <= max) return;
    const nu = a / d, nv = b / d, out = p.du * nu + p.dv * nv;
    p.u = cu + nu * max; p.v = cv + nv * max;
    if (out > 0) { p.du -= 1.8 * out * nu; p.dv -= 1.8 * out * nv; }
  }

  // Returns true when the puck crosses a goal line between the posts.
  function nets(p, before) {
    for (const end of [0, 1]) {
      const front = (u) => (end ? L - line - u : u - line); // > 0 is in front of the net
      const f = front(p.u), off = Math.abs(p.v - B / 2);
      if (off < mouth / 2 - r * .45 && front(before) > 0) { if (f <= 0) return true; continue; }
      const a = end ? L - line : line - depth;
      const nu = Math.max(a, Math.min(a + depth, p.u));
      const nv = Math.max(B / 2 - mouth / 2, Math.min(B / 2 + mouth / 2, p.v));
      if (nu === p.u && nv === p.v) p.v = B / 2 + (p.v < B / 2 ? -1 : 1) * (mouth / 2 + r);
      else bounce(p, nu, nv, r);
    }
    return false;
  }

  function step(dt) {
    moveGoalies(dt);
    const live = pucks.filter((p) => !p.gone);
    for (const p of live) {
      if (p.held) { // chase the pointer, so a held puck still hits things
        p.du = (p.held.u - p.u) * 22; p.dv = (p.held.v - p.v) * 22;
      } else {
        const drag = Math.exp(-.7 * dt);
        p.du *= drag; p.dv *= drag;
        if (Math.hypot(p.du, p.dv) < 5) p.du = p.dv = 0;
      }
      const fast = Math.hypot(p.du, p.dv);
      if (fast > 2200) { p.du *= 2200 / fast; p.dv *= 2200 / fast; }
      p.before = p.u;
      p.u += p.du * dt; p.v += p.dv * dt;
    }
    for (let i = 0; i < live.length; i++) for (let j = i + 1; j < live.length; j++) {
      const p = live[i], q = live[j], a = q.u - p.u, b = q.v - p.v, d = Math.hypot(a, b) || .01;
      if (d >= r * 2) continue;
      const nu = a / d, nv = b / d, gap = (r * 2 - d) / 2, k = (p.du - q.du) * nu + (p.dv - q.dv) * nv;
      p.u -= nu * gap; p.v -= nv * gap; q.u += nu * gap; q.v += nv * gap;
      if (k > 0) { const m = k * .95; p.du -= m * nu; p.dv -= m * nv; q.du += m * nu; q.dv += m * nv; }
    }
    for (const p of live) {
      bounce(p, L / 2, B / 2, faceR + r, .95);
      for (const g of goalies) bounce(p, g.u, g.v, r * 1.8);
      boards(p);
      if (nets(p, p.before)) goal(p);
    }
  }

  function goal(p) {
    p.gone = true; p.scored = true; p.held = null; p.du = p.dv = 0;
    p.el.classList.add('gone', 'in'); p.el.classList.remove('held');
    count();
    lamp.classList.remove('on'); void lamp.offsetWidth; lamp.classList.add('on');
    setTimeout(() => open(p), calm.matches ? 0 : 850);
  }

  function open(p) {
    if (dialog.open) { reset(p); return; }
    const copy = p.card.cloneNode(true);
    copy.removeAttribute('data-puck');
    for (const img of copy.querySelectorAll('img')) img.loading = 'eager';
    dialog.querySelector('div').replaceChildren(copy);
    dialog.setAttribute('aria-label', p.card.querySelector('h4').textContent);
    dialog.onclose = () => { reset(p); p.el.focus({ preventScroll: true }); };
    dialog.showModal();
  }
  function reset(p) {
    if (!p.gone) return;
    p.u = p.home[0] * L; p.v = p.home[1] * B; p.gone = false;
    p.el.classList.remove('gone'); paint();
  }
  dialog.querySelector('button').onclick = () => dialog.close();
  dialog.addEventListener('click', (e) => { if (e.target === dialog) dialog.close(); });

  const at = (e) => {
    const b = rink.getBoundingClientRect(), x = e.clientX - b.left - rink.clientLeft, y = e.clientY - b.top - rink.clientTop;
    return tall ? { u: y, v: x } : { u: x, v: y };
  };
  for (const p of pucks) {
    let from = null, moved = false, trail = [];
    p.el.addEventListener('pointerdown', (e) => {
      if (e.button) return;
      p.el.setPointerCapture(e.pointerId);
      from = at(e); moved = false; trail = [{ ...from, t: e.timeStamp }];
    });
    p.el.addEventListener('pointermove', (e) => {
      if (!from || p.gone) return;
      const now = at(e);
      if (!moved && Math.hypot(now.u - from.u, now.v - from.v) < 6) return;
      moved = true; p.held = now; p.el.classList.add('held');
      trail.push({ ...now, t: e.timeStamp });
      trail = trail.filter((s) => e.timeStamp - s.t < 90);
    });
    const drop = (e) => {
      if (p.held && !p.gone) {
        const recent = trail.filter((s) => e.timeStamp - s.t < 90), a = recent[0], b = recent[recent.length - 1];
        const dt = a ? Math.max(.016, (e.timeStamp - a.t) / 1000) : 1;
        p.du = a ? (b.u - a.u) / dt : 0; p.dv = a ? (b.v - a.v) / dt : 0;
      }
      p.held = null; from = null; p.el.classList.remove('held');
    };
    p.el.addEventListener('pointerup', drop);
    p.el.addEventListener('pointercancel', drop);
    p.el.addEventListener('click', () => { if (!moved && !p.gone) open(p); moved = false; });
  }

  // Run only while the rink is on screen.
  let last = 0, spare = 0, frame = 0;
  const STEP = 1 / 240;
  function tick(now) {
    spare += Math.min(.05, (now - last) / 1000); last = now;
    if (dialog.open) spare = 0;
    while (spare >= STEP) { step(STEP); spare -= STEP; }
    paint();
    frame = requestAnimationFrame(tick);
  }
  const seen = new IntersectionObserver(([e]) => {
    cancelAnimationFrame(frame);
    if (e.isIntersecting) { last = performance.now(); frame = requestAnimationFrame(tick); }
  });

  count(); size();
  if (!calm.matches) for (const p of pucks) { const a = Math.random() * 6.28; p.du = Math.cos(a) * 60; p.dv = Math.sin(a) * 60; }
  const resized = new ResizeObserver(size);
  resized.observe(rink);
  seen.observe(rink);
}
