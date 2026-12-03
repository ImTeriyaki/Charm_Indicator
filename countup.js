// Rolling numbers: when a number on the page changes (bento tiles, home card prices), its digits roll from the old
// value to the new one instead of the text just swapping. React Bits' CountUp "roll" mode (https://reactbits.dev,
// MIT + Commons Clause) ported to plain JavaScript: one column per digit on a 1.2em strip, staggered left to right,
// ease-out, with a vertical motion blur while a digit spins.
// Streamlit's own text stays in place (made see-through); the roll is drawn over it, so Streamlit can keep updating it.
// Note: Streamlit's sanitizer drops the whole script if its text contains a "<" right before a letter or "/" (a tag).
(function () {
  if (window.__countUp) return; // runs once per page, however often Streamlit reruns
  window.__countUp = true;

  const CELL = 1.2;     // em: height of one digit
  const STAGGER = 70;   // ms between columns
  const DURATION = 900; // ms per column
  const ease = t => 1 - Math.pow(1 - t, 3); // CountUp's easeOut, cubic-bezier(0.33, 1, 0.68, 1)
  const mod10 = v => ((v % 10) + 10) % 10;
  const reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  // what to roll: the tiles' value and note (app.py metric_grid) and the home cards' price and change
  const TARGETS = '.bento-tile__value, .bento-tile__note, [class*="st-key-widget_home_"] [data-testid="stMetricValue"] > div, '
    + '[class*="st-key-widget_home_"] [data-testid="stMetricDelta"] > div';
  const NS = 'http://www.w3.org/2000/svg';

  const style = document.createElement('style');
  style.textContent = `
  .cu-host { position: relative; }
  .cu-host.cu-on { color: transparent !important; }
  .cu-roll { position: absolute; left: 0; top: 50%; transform: translateY(-50%); display: inline-flex; white-space: pre;
    pointer-events: none; user-select: none; font-variant-numeric: tabular-nums; }
  .cu-slot { display: inline-block; height: ${CELL}em; line-height: ${CELL}em; overflow: hidden; }
  .cu-strip { display: flex; flex-direction: column; }
  .cu-strip span { height: ${CELL}em; }`;
  document.head.appendChild(style);

  // Streamlit's own text in a host (everything but the roll drawn over it)
  const source = host => [...host.childNodes].filter(n => !(n.classList && n.classList.contains('cu-roll')))
    .map(n => n.textContent).join('');
  const number = s => { const m = s.replace(/,/g, '').match(/-?\d+(\.\d+)?/); return m ? parseFloat(m[0]) : 0; };
  const isDigit = c => c !== undefined && c >= '0' && c <= '9';

  function roll(host, from, to) {
    const old = host.querySelector(':scope > .cu-roll');
    if (old) { old.__stop && old.__stop(); old.remove(); }
    if (reduced || from === to) { host.classList.remove('cu-on'); return; }
    const up = number(to) >= number(from);
    // line the two texts up from the right, so units, tens and cents meet their old selves
    const pad = Math.max(from.length, to.length);
    const a = from.padStart(pad, '\u0000'), b = to.padStart(pad, '\u0000');
    const box = document.createElement('span');
    box.className = 'cu-roll';
    box.setAttribute('aria-hidden', 'true');
    box.style.color = getComputedStyle(host).color;
    const svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('width', '0'); svg.setAttribute('height', '0');
    svg.style.position = 'absolute';
    const defs = svg.appendChild(document.createElementNS(NS, 'defs'));
    const uid = `cu${Math.random().toString(36).slice(2, 8)}`;
    const columns = [];
    for (let i = 0; i !== pad; i++) {
      const ca = a[i], cb = b[i];
      if (cb === '\u0000') continue; // the new text is shorter: this place is gone
      const slot = document.createElement('span');
      slot.className = 'cu-slot';
      if (!isDigit(cb) || !isDigit(ca) || ca === cb) { // a sign, comma, $ or an unchanged digit: no spin
        slot.textContent = cb;
        if (ca !== cb) slot.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 300, easing: 'ease-out' });
        box.appendChild(slot);
        continue;
      }
      const f = +ca, t = +cb;
      const strip = document.createElement('span');
      strip.className = 'cu-strip';
      const cells = [-1, 0, 1, 2].map(o => { const c = document.createElement('span'); c.textContent = mod10(f + o); strip.appendChild(c); return c; });
      slot.appendChild(strip);
      box.appendChild(slot);
      const filter = defs.appendChild(document.createElementNS(NS, 'filter'));
      filter.id = `${uid}-${columns.length}`;
      for (const [k, v] of [['x', '-20%'], ['y', '-50%'], ['width', '140%'], ['height', '200%']]) filter.setAttribute(k, v);
      const blur = filter.appendChild(document.createElementNS(NS, 'feGaussianBlur'));
      blur.setAttribute('stdDeviation', '0 0');
      columns.push({ strip, cells, blur, from: f, delta: up ? mod10(t - f) : -mod10(f - t), base: f, id: filter.id });
    }
    box.appendChild(svg);
    host.appendChild(box);
    host.classList.add('cu-on');

    const cell = CELL * (parseFloat(getComputedStyle(host).fontSize) || 16);
    const start = performance.now();
    let frame;
    const step = now => {
      let busy = false;
      columns.forEach((c, i) => {
        const u = Math.min(1, Math.max(0, (now - start - i * STAGGER) / DURATION));
        if (u !== 1) busy = true;
        const pos = c.from + c.delta * ease(u), base = Math.floor(pos);
        if (base !== c.base) { c.base = base; c.cells.forEach((n, o) => { n.textContent = mod10(base + o - 1); }); }
        c.strip.style.transform = `translateY(${(-(1 + pos - base) * CELL).toFixed(4)}em)`;
        // motion blur, stronger while the digit is fast
        const speed = Math.abs(c.delta) * 3 * Math.pow(1 - u, 2) / (DURATION / 1000); // digits per second
        const sigma = u > 0 && u !== 1 ? Math.min(cell * 0.05, (speed * cell) / 600) : 0;
        if (sigma > 0.2) { c.blur.setAttribute('stdDeviation', `0 ${sigma.toFixed(2)}`); c.strip.style.filter = `url(#${c.id})`; }
        else c.strip.style.filter = '';
      });
      if (busy) frame = requestAnimationFrame(step);
    };
    box.__stop = () => cancelAnimationFrame(frame);
    frame = requestAnimationFrame(step);
  }

  // tiles drawn with st.html are rebuilt whenever their text changes, so remember each one's last text by its key
  const last = new Map();
  const keyOf = el => {
    const tile = el.closest('[data-key]');
    return tile ? `${tile.dataset.key}|${el.className}` : null;
  };

  const scan = () => {
    document.querySelectorAll(TARGETS).forEach(host => {
      if (host.__cu) return;
      host.__cu = true;
      host.classList.add('cu-host');
      const text = source(host), key = keyOf(host);
      host.__cuText = text;
      if (key) {
        const prev = last.get(key);
        last.set(key, text);
        if (prev !== undefined && prev !== text) roll(host, prev, text);
      }
    });
  };

  new MutationObserver(records => {
    let added = false;
    for (const r of records) {
      const el = r.target.nodeType === 3 ? r.target.parentElement : r.target;
      if (!el || el.closest('.cu-roll')) continue; // our own drawing
      if (r.type === 'childList' && r.addedNodes.length) added = true;
      const host = el.closest('.cu-host');
      if (host && host.__cu) { // Streamlit changed a host's text in place (home card prices)
        const text = source(host);
        if (text !== host.__cuText) {
          roll(host, host.__cuText, text);
          host.__cuText = text;
          const key = keyOf(host);
          if (key) last.set(key, text);
        }
      }
    }
    if (added) scan();
  }).observe(document.body, { childList: true, subtree: true, characterData: true });
  scan();
})();
