// Menu bar at the top of the dashboard: React Bits' CardNav (https://reactbits.dev, MIT + Commons Clause), ported to
// plain JavaScript. The CSS is the component's own; the arrow icon is drawn here instead of using @hugeicons.
// Its cards jump to the dashboard's widgets instead of opening pages.
// Note: Streamlit's sanitizer drops the whole script if its text contains a "<" right before a letter or "/" (a tag),
// so every element is built with createElement, never from an HTML string.
(function () {
  const mount = document.currentScript && document.currentScript.previousElementSibling;
  if (!mount || mount.dataset.built) return;
  mount.dataset.built = '1';

  // ---------- what the menu shows ----------
  const ACCENT = '#f97316'; // orange button
  const LOGO = 'Teriyaki Stock Dashboard';
  const go = id => () => { // scroll to a widget box (keyed "widget_" plus its id in app.py)
    const box = document.querySelector(`.st-key-widget_${id}`);
    if (box) box.scrollIntoView({ behavior: 'smooth', block: 'start' });
  };
  const clickSidebar = label => () => {
    const button = [...document.querySelectorAll('[data-testid="stSidebar"] button')]
      .find(b => b.textContent.includes(label));
    if (button) button.click();
  };
  const openGuide = () => {
    go('guide')();
    const summary = document.querySelector('.st-key-widget_guide details:not([open]) summary');
    if (summary) summary.click();
  };
  const ITEMS = [
    {
      label: 'Indicators',
      description: 'Where price may pin, stall or speed up.',
      links: [
        { label: 'Anchor, Magnet & Flip', widget: 'levels' },
        { label: 'Support & resistance', widget: 'sr' },
        { label: 'Charm by strike', widget: 'charm' }
      ]
    },
    {
      label: 'Charts',
      description: 'Price with levels, live trades and the biggest charm strikes.',
      links: [
        { label: 'Price chart', widget: 'price' },
        { label: 'Live price', widget: 'live' },
        { label: 'Largest charm strikes', widget: 'table' }
      ]
    },
    {
      label: 'Your setup',
      description: 'Favorites, layout and the plain-English guide.',
      links: [
        { label: 'Favorites', widget: 'favorites' },
        { label: 'Customize layout', onClick: clickSidebar('Customize layout') },
        { label: 'How to read this', widget: 'guide', onClick: openGuide }
      ]
    }
  ];
  const CTA = { label: 'How to read', onClick: openGuide };

  // ---------- the component's settings and CSS ----------
  const settings = { cardEffect: 'rise', stagger: 0.12, bounce: 0.2, speed: 1, cardHeight: 176, maxWidth: 800 };
  const NARROW = 560;
  const EASE_OUT = 'cubic-bezier(0.22, 1, 0.36, 1)';
  const THEMES = {
    dark: {
      '--cn-panel': 'rgba(38, 35, 46, 0.72)', '--cn-edge': 'rgba(255, 255, 255, 0.08)',
      '--cn-highlight': 'rgba(255, 255, 255, 0.07)',
      '--cn-shadow': '0 24px 48px -20px rgba(0, 0, 0, 0.8), 0 6px 16px -8px rgba(0, 0, 0, 0.5)',
      '--cn-text': '#f4f4f5', '--cn-muted': 'rgba(244, 244, 245, 0.56)', '--cn-hover': 'rgba(255, 255, 255, 0.06)',
      '--cn-ring': 'rgba(244, 244, 245, 0.55)', '--cn-tile': 'linear-gradient(180deg, #34303d 0%, #27242f 100%)',
      '--cn-tile-rim': 'inset 0 0 0 1px rgba(255, 255, 255, 0.06), inset 0 1px 0 rgba(255, 255, 255, 0.1), 0 4px 10px -4px rgba(0, 0, 0, 0.6)'
    },
    light: {
      '--cn-panel': 'rgba(244, 244, 246, 0.84)', '--cn-edge': 'rgba(24, 24, 27, 0.07)',
      '--cn-highlight': 'rgba(255, 255, 255, 0.95)',
      '--cn-shadow': '0 24px 48px -24px rgba(24, 24, 27, 0.3), 0 6px 16px -10px rgba(24, 24, 27, 0.16)',
      '--cn-text': '#18181b', '--cn-muted': 'rgba(24, 24, 27, 0.56)', '--cn-hover': 'rgba(24, 24, 27, 0.05)',
      '--cn-ring': 'rgba(24, 24, 27, 0.45)', '--cn-tile': 'linear-gradient(180deg, #ffffff 0%, #f8f8fa 100%)',
      '--cn-tile-rim': 'inset 0 0 0 1px rgba(24, 24, 27, 0.07), inset 0 1px 0 rgba(255, 255, 255, 1), 0 4px 10px -5px rgba(24, 24, 27, 0.22)'
    }
  };

  if (!document.getElementById('card-nav-css')) {
    const css = document.createElement('style');
    css.id = 'card-nav-css';
    css.textContent = `
/* lift Streamlit's wrapper around the menu so the open menu lies over the widgets below it */
[data-testid="stElementContainer"]:has(.card-nav-mount) { position: relative; z-index: 1000; }
.card-nav { position: relative; width: 100%; max-width: var(--cn-max); height: var(--cn-bar); margin: 0 auto;
  font-size: 14px; line-height: 1.4; -webkit-tap-highlight-color: transparent; }
.card-nav__panel { position: absolute; top: 0; right: 0; left: 0; z-index: 10; height: var(--cn-bar);
  border-radius: var(--cn-radius); overflow: hidden; background: var(--cn-panel); box-shadow: var(--cn-shadow);
  -webkit-backdrop-filter: var(--cn-blur); backdrop-filter: var(--cn-blur); }
.card-nav__rim { position: absolute; inset: 0; z-index: 3; border-radius: inherit;
  box-shadow: inset 0 0 0 1px var(--cn-edge), inset 0 1px 0 var(--cn-highlight); pointer-events: none; }
.card-nav__bar { position: relative; z-index: 2; display: grid; grid-template-columns: 1fr auto 1fr;
  align-items: center; height: var(--cn-bar); padding: 0 var(--cn-inset); box-sizing: border-box; }
.card-nav__menu { display: inline-flex; align-items: center; gap: 10px; justify-self: start;
  height: calc(var(--cn-bar) - var(--cn-inset) * 2); padding: 0 14px 0 16px; border: 0;
  border-radius: calc(var(--cn-radius) - var(--cn-inset)); background: none; color: var(--cn-text);
  font-family: inherit; font-size: inherit; font-weight: 500; cursor: pointer; outline: none;
  transition: background-color 0.2s ease; }
.card-nav__menu:hover { background: var(--cn-hover); }
.card-nav__menu:focus-visible, .card-nav__logo:focus-visible, .card-nav__cta:focus-visible,
.card-nav__link:focus-visible { outline: 2px solid var(--cn-ring); outline-offset: 2px; }
.card-nav__burger { position: relative; width: 18px; height: 12px; }
.card-nav__line { position: absolute; left: 0; width: 100%; height: 1.5px; border-radius: 2px; background: currentColor;
  transition: transform 0.5s cubic-bezier(0.22, 1, 0.36, 1), top 0.5s cubic-bezier(0.22, 1, 0.36, 1); }
.card-nav__line--top { top: 2.25px; }
.card-nav__line--bottom { top: 8.25px; }
.card-nav[data-open] .card-nav__line--top { top: 5.25px; transform: rotate(45deg); }
.card-nav[data-open] .card-nav__line--bottom { top: 5.25px; transform: rotate(-45deg); }
.card-nav__menu-label { position: relative; display: inline-grid; overflow: hidden; }
.card-nav__word { grid-area: 1 / 1; transition: transform 0.5s cubic-bezier(0.22, 1, 0.36, 1); }
.card-nav__word--close { transform: translateY(110%); }
.card-nav[data-open] .card-nav__word--open { transform: translateY(-110%); }
.card-nav[data-open] .card-nav__word--close { transform: translateY(0); }
.card-nav__logo { display: inline-flex; align-items: center; justify-self: center; height: var(--cn-logo);
  color: var(--cn-text); text-decoration: none; outline: none; font-weight: 700; font-size: 16px;
  letter-spacing: -0.01em; white-space: nowrap; }
.card-nav__logo-dot { color: var(--cn-cta); }
.card-nav__cta { display: inline-flex; align-items: center; justify-content: center; justify-self: end;
  height: calc(var(--cn-bar) - var(--cn-inset) * 2); padding: 0 16px; border: 0;
  border-radius: calc(var(--cn-radius) - var(--cn-inset)); background: var(--cn-cta); box-shadow: var(--cn-cta-shadow);
  color: var(--cn-cta-ink); font-family: inherit; font-size: inherit; font-weight: 600; white-space: nowrap;
  text-decoration: none; cursor: pointer; outline: none; transition: filter 0.2s ease; }
.card-nav__cta:hover { filter: var(--cn-cta-hover); }
.card-nav[data-narrow] .card-nav__bar { grid-template-columns: auto 1fr auto; }
.card-nav[data-narrow] .card-nav__logo { grid-column: 1; grid-row: 1; justify-self: start; padding-left: 14px; }
.card-nav[data-narrow] .card-nav__menu { grid-column: 3; grid-row: 1; justify-self: end; }
.card-nav[data-narrow] .card-nav__bar > .card-nav__cta { display: none; }
.card-nav:not([data-narrow]) .card-nav__cta-row { display: none; }
.card-nav__content { position: absolute; top: var(--cn-bar); right: 0; left: 0; display: flex; flex-direction: column;
  gap: var(--cn-gap); padding: 0 var(--cn-inset) var(--cn-inset); box-sizing: border-box; perspective: 900px;
  visibility: hidden; }
.card-nav[data-shown] .card-nav__content { visibility: visible; }
.card-nav__cards { display: flex; gap: var(--cn-gap); }
.card-nav[data-narrow] .card-nav__cards { flex-direction: column; }
.card-nav__card { position: relative; display: flex; flex: 1 1 0; flex-direction: column; gap: 18px; min-width: 0;
  min-height: var(--cn-card); padding: 16px 16px 14px; border-radius: calc(var(--cn-radius) - var(--cn-inset));
  box-sizing: border-box; background: var(--cn-tile); box-shadow: var(--cn-tile-rim); color: var(--cn-text);
  transform-origin: 50% 0; will-change: transform, opacity; }
.card-nav[data-narrow] .card-nav__card { flex: none; min-height: 0; gap: 10px; padding: 14px 14px 12px; }
.card-nav[data-narrow] .card-nav__links { flex-direction: row; flex-wrap: wrap; gap: 2px 16px; }
.card-nav__card-head { display: flex; flex-direction: column; gap: 4px; }
.card-nav__label { font-size: 17px; font-weight: 600; letter-spacing: -0.015em; }
.card-nav__description { margin: 0; color: var(--cn-muted); font-size: 13px; line-height: 1.45; }
.card-nav__links { display: flex; flex-direction: column; gap: 2px; margin: auto 0 0; padding: 0; list-style: none; }
.card-nav__link { display: inline-flex; align-items: center; gap: 8px; padding: 3px 0; border: 0; border-radius: 6px;
  background: none; color: inherit; font-family: inherit; font-size: 14px; font-weight: 500; text-decoration: none;
  cursor: pointer; outline: none; opacity: 0.82; transition: opacity 0.2s ease; }
.card-nav__link:hover { opacity: 1; }
.card-nav__link[disabled] { opacity: 0.35; cursor: default; }
.card-nav__arrow { position: relative; display: inline-block; flex: none; width: 14px; height: 14px; overflow: hidden; }
.card-nav__arrow-icon { position: absolute; inset: 0; width: 100%; height: 100%;
  transition: transform 0.45s cubic-bezier(0.22, 1, 0.36, 1); }
.card-nav__arrow-icon--in { transform: translate(-110%, 110%); }
.card-nav__link:not([disabled]):hover .card-nav__arrow-icon--out,
.card-nav__link:focus-visible .card-nav__arrow-icon--out { transform: translate(110%, -110%); }
.card-nav__link:not([disabled]):hover .card-nav__arrow-icon--in,
.card-nav__link:focus-visible .card-nav__arrow-icon--in { transform: translate(0, 0); }
.card-nav__cta--wide { display: flex; width: 100%; height: 44px; }
@media (prefers-reduced-motion: reduce) {
  .card-nav__line, .card-nav__word, .card-nav__arrow-icon { transition: none; }
}`;
    document.head.appendChild(css);
  }

  // ---------- helpers ----------
  const clamp = (value, min, max) => Math.min(max, Math.max(min, value));
  const easeOut = t => 1 - (1 - t) ** 3;
  const contrastInk = color => {
    const hex = String(color || '').trim().replace('#', '');
    if (!/^([0-9a-f]{3}|[0-9a-f]{6})$/i.test(hex)) return null;
    const full = hex.length === 3 ? hex.split('').map(c => c + c).join('') : hex;
    const channel = index => {
      const value = parseInt(full.slice(index, index + 2), 16) / 255;
      return value <= 0.04045 ? value / 12.92 : ((value + 0.055) / 1.055) ** 2.4;
    };
    return 0.2126 * channel(0) + 0.7152 * channel(2) + 0.0722 * channel(4) > 0.36 ? '#121016' : '#ffffff';
  };
  const el = (tag, className, text) => {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text) node.textContent = text;
    return node;
  };
  const arrowIcon = className => { // stands in for Hugeicons' ArrowUpRight01Icon
    const svg = document.createElementNS('http://www.w3.org/2000/svg', 'svg');
    svg.setAttribute('viewBox', '0 0 24 24');
    svg.setAttribute('class', className);
    svg.setAttribute('fill', 'none');
    svg.setAttribute('stroke', 'currentColor');
    svg.setAttribute('stroke-width', '2');
    svg.setAttribute('stroke-linecap', 'round');
    svg.setAttribute('stroke-linejoin', 'round');
    const path = document.createElementNS('http://www.w3.org/2000/svg', 'path');
    path.setAttribute('d', 'M7 17 17 7M8 7h9v9');
    svg.appendChild(path);
    return svg;
  };

  // ---------- build the DOM (what the React component rendered) ----------
  const bg = (getComputedStyle(document.body).backgroundColor.match(/[\d.]+/g) || [14, 17, 23]).map(Number);
  const theme = (0.299 * bg[0] + 0.587 * bg[1] + 0.114 * bg[2]) / 255 > 0.5 ? 'light' : 'dark';
  const root = el('div', 'card-nav');
  const vars = {
    ...THEMES[theme], '--cn-max': `${settings.maxWidth}px`, '--cn-bar': '60px', '--cn-inset': '8px',
    '--cn-gap': '8px', '--cn-radius': '18px', '--cn-logo': '24px', '--cn-card': `${settings.cardHeight}px`,
    '--cn-blur': 'blur(20px) saturate(1.6)', '--cn-cta': ACCENT, '--cn-cta-ink': contrastInk(ACCENT) || '#ffffff',
    '--cn-cta-shadow': 'inset 0 1px 0 rgba(255, 255, 255, 0.22), 0 6px 16px -6px rgba(0, 0, 0, 0.45)',
    '--cn-cta-hover': 'brightness(1.08)'
  };
  Object.entries(vars).forEach(([k, v]) => root.style.setProperty(k, v));

  const panel = el('nav', 'card-nav__panel');
  panel.setAttribute('aria-label', 'Dashboard');
  const bar = el('div', 'card-nav__bar');
  const menu = el('button', 'card-nav__menu');
  menu.type = 'button';
  menu.setAttribute('aria-expanded', 'false');
  menu.setAttribute('aria-controls', 'card-nav-content');
  const burger = el('span', 'card-nav__burger');
  burger.setAttribute('aria-hidden', 'true');
  burger.append(el('span', 'card-nav__line card-nav__line--top'), el('span', 'card-nav__line card-nav__line--bottom'));
  const label = el('span', 'card-nav__menu-label');
  const wordOpen = el('span', 'card-nav__word card-nav__word--open', 'Menu');
  const wordClose = el('span', 'card-nav__word card-nav__word--close', 'Close');
  wordClose.setAttribute('aria-hidden', 'true');
  label.append(wordOpen, wordClose);
  menu.append(burger, label);

  const logo = el('a', 'card-nav__logo');
  logo.href = '#';
  logo.setAttribute('aria-label', LOGO);
  logo.append(el('span', '', 'Teriyaki'), el('span', 'card-nav__logo-dot', '·'), el('span', '', 'Stock Dashboard'));
  // the logo goes back to the home screen (by clicking the page's own Home button); on the home screen, to the top
  logo.addEventListener('click', e => {
    e.preventDefault();
    const home = [...document.querySelectorAll('.st-key-hdr button')]
      .find(b => /Home|⌂/.test(b.textContent));
    if (home) return home.click();
    window.scrollTo({ top: 0, behavior: 'smooth' });
    document.querySelector('[data-testid="stMain"]')?.scrollTo?.({ top: 0, behavior: 'smooth' });
  });

  const ctaButton = wide => {
    const b = el('button', wide ? 'card-nav__cta card-nav__cta--wide' : 'card-nav__cta', CTA.label);
    b.type = 'button';
    b.addEventListener('click', e => { if (wide) setOpen(false); CTA.onClick(e); });
    return b;
  };
  bar.append(menu, logo, ctaButton(false));

  const content = el('div', 'card-nav__content');
  content.id = 'card-nav-content';
  content.setAttribute('aria-hidden', 'true');
  const cardsBox = el('div', 'card-nav__cards');
  const cards = [];
  const links = [];
  ITEMS.forEach(item => {
    const card = el('div', 'card-nav__card');
    const head = el('div', 'card-nav__card-head');
    head.append(el('span', 'card-nav__label', item.label));
    if (item.description) head.append(el('p', 'card-nav__description', item.description));
    const list = el('ul', 'card-nav__links');
    item.links.forEach(link => {
      const li = el('li');
      const a = el('button', 'card-nav__link');
      a.type = 'button';
      a.tabIndex = -1;
      const arrow = el('span', 'card-nav__arrow');
      arrow.setAttribute('aria-hidden', 'true');
      arrow.append(arrowIcon('card-nav__arrow-icon card-nav__arrow-icon--out'),
        arrowIcon('card-nav__arrow-icon card-nav__arrow-icon--in'));
      a.append(arrow, document.createTextNode(link.label));
      a.addEventListener('click', e => {
        if (a.disabled) return;
        setOpen(false);
        (link.onClick || go(link.widget))(e);
      });
      links.push({ a, link });
      li.append(a);
      list.append(li);
    });
    card.append(head, list);
    cards.push(card);
    cardsBox.append(card);
  });
  const ctaRow = el('div', 'card-nav__cta-row');
  ctaRow.append(ctaButton(true));
  content.append(cardsBox, ctaRow);
  panel.append(bar, content, el('span', 'card-nav__rim'));
  root.append(panel);
  mount.append(root);

  // ---------- open / close: the component's spring animation ----------
  let open = false;
  const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  const state = { p: 0, v: 0, height: content.offsetHeight };
  let raf = 0;
  let last = 0;
  const narrowNow = () => root.hasAttribute('data-narrow');
  const animated = () => (narrowNow() ? [...cards, ctaRow] : cards);

  const render = () => {
    const barHeight = parseFloat(getComputedStyle(panel).getPropertyValue('--cn-bar')) || 60;
    panel.style.height = `${barHeight + Math.max(0, state.p) * state.height}px`;
    const list = animated();
    const count = list.length;
    const lag = count > 1 ? Math.min(settings.stagger, 0.7 / (count - 1)) : 0;
    const span = 1 - lag * (count - 1);
    list.forEach((card, index) => {
      const local = clamp((state.p - index * lag) / Math.max(span, 0.05), 0, 1);
      const e = easeOut(local);
      if (settings.cardEffect === 'unfold') {
        card.style.transform = `translateY(${(1 - e) * -10}px) rotateX(${(1 - e) * -72}deg)`;
        card.style.opacity = `${clamp(local * 1.8, 0, 1)}`;
        card.style.filter = '';
      } else if (settings.cardEffect === 'fade') {
        card.style.transform = `translateY(${(1 - e) * 6}px)`;
        card.style.opacity = `${e}`;
        card.style.filter = e < 0.999 ? `blur(${(1 - e) * 6}px)` : '';
      } else {
        card.style.transform = `translateY(${(1 - e) * 26}px) scale(${0.97 + 0.03 * e})`;
        card.style.opacity = `${e}`;
        card.style.filter = '';
      }
    });
  };

  const tick = now => {
    raf = 0;
    const dt = last ? Math.min(0.05, (now - last) / 1000) : 1 / 60;
    last = now;
    const target = open ? 1 : 0;
    if (reduce) {
      state.p = target;
      state.v = 0;
    } else {
      const k = 160 * settings.speed * settings.speed;
      const zeta = open ? 1 - 0.68 * settings.bounce : 1;
      const steps = Math.ceil(dt / (1 / 240));
      const h = dt / steps;
      for (let i = 0; i < steps; i++) {
        state.v += (-k * (state.p - target) - 2 * zeta * Math.sqrt(k) * state.v) * h;
        state.p += state.v * h;
      }
    }
    const done = Math.abs(state.p - target) < 0.0005 && Math.abs(state.v) < 0.002;
    if (done) {
      state.p = target;
      state.v = 0;
    }
    render();
    if (done && target === 0) root.removeAttribute('data-shown');
    if (!done) raf = requestAnimationFrame(tick);
  };
  const wake = () => {
    if (!raf) {
      last = 0;
      raf = requestAnimationFrame(tick);
    }
  };

  function setOpen(next) {
    if (next === open) return;
    open = next;
    root.toggleAttribute('data-open', open);
    if (open) {
      root.setAttribute('data-shown', '');
      // grey out links to widgets that are hidden in Customize layout
      links.forEach(({ a, link }) => {
        a.disabled = Boolean(link.widget) && !link.onClick && !document.querySelector(`.st-key-widget_${link.widget}`);
      });
    }
    menu.setAttribute('aria-expanded', String(open));
    wordOpen.setAttribute('aria-hidden', String(open));
    wordClose.setAttribute('aria-hidden', String(!open));
    content.setAttribute('aria-hidden', String(!open));
    links.forEach(({ a }) => { a.tabIndex = open ? 0 : -1; });
    state.height = content.offsetHeight;
    render();
    wake();
  }
  menu.addEventListener('click', () => setOpen(!open));

  // close on a click outside or on Escape
  document.addEventListener('pointerdown', e => {
    if (open && !(e.target instanceof Node && root.contains(e.target))) setOpen(false);
  });
  document.addEventListener('keydown', e => {
    if (open && e.key === 'Escape') {
      setOpen(false);
      menu.focus();
    }
  });

  // narrow screens: logo left, menu right, the button moves to the bottom of the menu
  new ResizeObserver(() => {
    root.toggleAttribute('data-narrow', root.offsetWidth < NARROW);
    state.height = content.offsetHeight;
    render();
  }).observe(root);
  new ResizeObserver(() => {
    state.height = content.offsetHeight;
    render();
  }).observe(content);
  render();

  // intro: the bar unrolls from its center
  if (!reduce && panel.animate) {
    const width = panel.offsetWidth;
    const height = panel.offsetHeight;
    const radius = parseFloat(getComputedStyle(panel).borderTopLeftRadius) || 18;
    panel.animate(
      [
        { clipPath: `inset(0px ${Math.max(0, (width - height) / 2)}px round ${height / 2}px)`, opacity: 0 },
        { clipPath: `inset(0px 0px round ${radius}px)`, opacity: 1 }
      ],
      { duration: 820, easing: EASE_OUT, fill: 'backwards' }
    );
    Array.from(bar.children).forEach((child, index) => {
      child.animate(
        [{ opacity: 0, transform: 'translateY(8px)' }, { opacity: 1, transform: 'translateY(0)' }],
        { duration: 560, delay: 220 + index * 70, easing: EASE_OUT, fill: 'backwards' }
      );
    });
  }
})();
