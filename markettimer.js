// Market timer under the menu bar: time left until the US stock market (NYSE) opens or closes, in New York time, with
// rolling digits from React Bits' Counter (https://reactbits.dev, MIT + Commons Clause), in plain JavaScript.
// Knows weekends, the NYSE holidays and the 1:00 p.m. early closes for 2026 and 2027 (nyse.com/markets/hours-calendars).
// Note: Streamlit's sanitizer drops the whole script if its text contains a "<" right before a letter or "/" (a tag).
(function () {
  if (window.__marketTimer) return; // runs once per page, however often Streamlit reruns
  window.__marketTimer = true;

  const HOLIDAYS = new Set([
    '2026-01-01', '2026-01-19', '2026-02-16', '2026-04-03', '2026-05-25', '2026-06-19', '2026-07-03', '2026-09-07',
    '2026-11-26', '2026-12-25', '2027-01-01', '2027-01-18', '2027-02-15', '2027-03-26', '2027-05-31', '2027-06-18',
    '2027-07-05', '2027-09-06', '2027-11-25', '2027-12-24'
  ]);
  const EARLY_CLOSE = new Set(['2026-11-27', '2026-12-24', '2027-11-26']); // close at 1:00 p.m.
  const H = 3600e3, DAY = 24 * H;

  const style = document.createElement('style');
  style.textContent = `
  .market-timer {
    display: flex; flex-wrap: wrap; align-items: center; justify-content: center; gap: 6px 12px;
    width: fit-content; max-width: 100%; margin: 0 auto; padding: 10px 18px; box-sizing: border-box;
    border-radius: 14px; border: 1px solid rgba(128, 128, 128, 0.25); background: var(--mt-bg); font-size: 14px;
  }
  .market-timer__dot { width: 9px; height: 9px; border-radius: 50%; background: var(--mt-dot); box-shadow: 0 0 10px var(--mt-dot); }
  .market-timer__label { opacity: 0.85; }
  .market-timer__until { opacity: 0.6; font-size: 12.5px; }
  .market-timer .counter { font-size: 24px; font-weight: 700; color: #f97316; font-variant-numeric: tabular-nums; --counter-fade: 0.2em; }

  /* React Bits' Counter, as given */
  .counter { position: relative; display: inline-flex; align-items: baseline; line-height: 1; white-space: nowrap; direction: ltr; unicode-bidi: isolate; }
  .counter__sr { position: absolute; width: 1px; height: 1px; margin: -1px; padding: 0; overflow: hidden; clip-path: inset(50%); white-space: nowrap; border: 0; }
  .counter__row { display: inline-flex; align-items: baseline; margin: 0 calc(var(--counter-gap, 0px) / -2); user-select: none; -webkit-user-select: none; }
  .counter__digit, .counter__symbol { margin: 0 calc(var(--counter-gap, 0px) / 2 * var(--counter-shown, 1)); opacity: var(--counter-shown, 1); }
  .counter__digit { position: relative; display: inline-block; box-sizing: content-box; line-height: calc(1em + var(--counter-padding, 0px)); text-align: center; }
  .counter__sizer { visibility: hidden; }
  .counter__window {
    position: absolute; top: calc(var(--counter-fade, 0em) * -1); right: 0; bottom: calc(var(--counter-fade, 0em) * -1); left: 0;
    overflow: hidden; pointer-events: none;
    mask-image: linear-gradient(transparent, #000 var(--counter-fade), #000 calc(100% - var(--counter-fade)), transparent);
  }
  .counter__strip { position: absolute; inset: 0; }
  .counter__numeral {
    position: absolute; inset: 0; display: flex; align-items: center; justify-content: center; will-change: transform;
    transform: translateY(calc(var(--o, 0) * 100%)); transition: transform 520ms cubic-bezier(0.34, 1.4, 0.64, 1);
  }
  .counter__symbol { position: relative; display: inline-flex; justify-content: center; clip-path: inset(-0.5em 0); }
  .counter__symbol-text { display: inline-block; white-space: pre; }`;
  document.head.appendChild(style);

  // New York wall-clock time, as milliseconds in a UTC Date (so the date math below ignores the PC's own time zone)
  const fmt = new Intl.DateTimeFormat('en-US', {
    timeZone: 'America/New_York', hourCycle: 'h23', year: 'numeric', month: '2-digit', day: '2-digit',
    hour: '2-digit', minute: '2-digit', second: '2-digit'
  });
  const nyNow = () => {
    const p = {};
    for (const x of fmt.formatToParts(new Date())) p[x.type] = x.value;
    return Date.UTC(+p.year, +p.month - 1, +p.day, +p.hour % 24, +p.minute, +p.second);
  };
  const iso = ms => new Date(ms).toISOString().slice(0, 10);
  // the day's closing hour, or null when the market is shut all day
  const closeHour = day => {
    const wd = new Date(day).getUTCDay();
    if (wd === 0 || wd === 6 || HOLIDAYS.has(iso(day))) return null;
    return EARLY_CLOSE.has(iso(day)) ? 13 : 16;
  };
  // times are shown in Central, always one hour behind New York (both switch daylight saving on the same nights)
  const clock = ms => {
    ms -= H;
    const d = new Date(ms), h = d.getUTCHours(), m = String(d.getUTCMinutes()).padStart(2, '0');
    return `${h % 12 || 12}:${m} ${h >= 12 ? 'p.m.' : 'a.m.'}`;
  };

  // what the market is doing now and the next open or close
  // shortcut: wall-clock math, so a countdown across a daylight-saving switch night is off by an hour until it passes
  const status = () => {
    const now = nyNow(), today = now - (now % DAY), tod = now - today; // tod: time of day
    const tc = closeHour(today);
    for (let k = 0; k !== 15; k++) {
      const day = today + k * DAY, ch = closeHour(day);
      if (ch === null) continue;
      const open = day + 9.5 * H, close = day + ch * H;
      if (now >= close) continue;
      if (now >= open) {
        return { open: true, left: close - now, label: 'Market open · closes in',
                 until: `at ${clock(close)} CT` + (ch === 13 ? ' (early close)' : '') };
      }
      let label = 'Market closed · opens in';
      if (k === 0 && tod >= 4 * H) label = 'Pre-market · opens in';
      else if (k !== 0 && tc !== null && tod >= tc * H && tod < 20 * H) label = 'After hours · next open in';
      const when = k === 0 ? '' : new Date(day).toLocaleDateString('en-US', { weekday: 'short', timeZone: 'UTC' }) + ' ';
      return { open: false, pre: label.startsWith('Pre'), left: open - now, label, until: `at ${when}${clock(open)} CT` };
    }
    return null;
  };

  const pad = n => String(n).padStart(2, '0');
  const text = ms => {
    const s = Math.max(0, Math.round(ms / 1000)), d = Math.floor(s / 86400);
    return (d ? `${d}d ` : '') + `${pad(Math.floor(s / 3600) % 24)}:${pad(Math.floor(s / 60) % 60)}:${pad(s % 60)}`;
  };

  const el = (tag, cls, txt) => {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (txt !== undefined) e.textContent = txt;
    return e;
  };
  const makeDigit = () => {
    const d = el('span', 'counter__digit');
    d.appendChild(el('span', 'counter__sizer', '0'));
    const win = d.appendChild(el('span', 'counter__window'));
    const strip = win.appendChild(el('span', 'counter__strip'));
    for (let i = 0; i !== 10; i++) strip.appendChild(el('span', 'counter__numeral', String(i)));
    return d;
  };
  // roll a digit to v: each numeral sits (i - v) rows away, wrapped to -5..4; one that wraps jumps without sliding
  const setDigit = (d, v) => {
    d.querySelectorAll('.counter__numeral').forEach((n, i) => {
      const o = ((i - v + 15) % 10) - 5, prev = +(n.style.getPropertyValue('--o') || o);
      n.style.transition = Math.abs(o - prev) > 1 ? 'none' : '';
      n.style.setProperty('--o', o);
    });
  };

  let shape = '';
  const render = () => {
    const mount = document.querySelector('.market-timer-mount');
    if (!mount) return;
    let box = mount.querySelector('.market-timer');
    if (!box) {
      box = mount.appendChild(el('div', 'market-timer'));
      const rgb = getComputedStyle(document.body).backgroundColor.match(/[\d.]+/g) || [14, 17, 23];
      box.style.setProperty('--mt-bg', `rgba(${rgb.slice(0, 3).join(',')}, 0.86)`);
      box.title = 'US stock market (NYSE) regular hours, 8:30 a.m. to 3:00 p.m. Central (9:30 to 4:00 New York), with holidays and early closes';
      box.append(el('span', 'market-timer__dot'), el('span', 'market-timer__label'), el('span', 'counter'),
                 el('span', 'market-timer__until'));
      shape = '';
    }
    const s = status();
    if (!s) return;
    box.style.setProperty('--mt-dot', s.open ? '#22c55e' : s.pre ? '#f59e0b' : '#71717a');
    box.querySelector('.market-timer__label').textContent = s.label;
    box.querySelector('.market-timer__until').textContent = s.until;
    const t = text(s.left), counter = box.querySelector('.counter');
    const newShape = t.replace(/\d/g, '0');
    if (newShape !== shape) { // digits or symbols changed places (e.g. the days part came or went): rebuild
      shape = newShape;
      counter.replaceChildren(el('span', 'counter__sr'), el('span', 'counter__row'));
      const row = counter.querySelector('.counter__row');
      for (const ch of t) {
        if (/\d/.test(ch)) row.appendChild(makeDigit());
        else row.appendChild(el('span', 'counter__symbol')).appendChild(el('span', 'counter__symbol-text', ch));
      }
    }
    counter.querySelector('.counter__sr').textContent = t;
    const digits = counter.querySelectorAll('.counter__digit');
    [...t.replace(/\D/g, '')].forEach((c, i) => setDigit(digits[i], +c));
  };

  const tick = () => { render(); setTimeout(tick, 1000 - (Date.now() % 1000) + 5); };
  tick();
})();
