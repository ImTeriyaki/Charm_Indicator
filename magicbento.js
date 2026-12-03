// Home-screen stock cards: React Bits' MagicBento card effects (https://reactbits.dev, MIT + Commons Clause), in plain
// JavaScript: a spotlight that follows the cursor, a border that glows as the cursor gets near, a small tilt, a press,
// and a staggered spring-in when the cards appear. Clicking anywhere on a card opens its dashboard.
// Note: Streamlit's sanitizer drops the whole script if its text contains a "<" right before a letter or "/" (a tag).
(function () {
  if (window.__magicBento) return; // runs once per page, however often Streamlit reruns
  window.__magicBento = true;

  const CARD = '[class*="st-key-widget_home_"]'; // the home cards (keyed in app.py)
  const GLOW = '249, 115, 22'; // orange, as r, g, b
  const NEAR = 160; // px: how far from a card its border starts to glow
  const TILT = 5; // degrees at the card's edge

  // the 0..1 steps MagicBento uses to fade its radial gradients
  const fade = (alpha, k) => [1, 0.973, 0.837, 0.593, 0.317, 0.104, 0.009]
    .map((f, i) => `rgba(${GLOW}, calc(${alpha} * var(${k}, 0) * ${f})) ${i * 15}%`).join(', ') + `, rgba(${GLOW}, 0) 100%`;

  const style = document.createElement('style');
  style.textContent = `
  ${CARD} {
    --mb-spring: cubic-bezier(0.34, 1.4, 0.64, 1);
    position: relative; isolation: isolate; cursor: pointer; will-change: transform;
    transform: perspective(900px) rotateX(var(--mb-rx, 0deg)) rotateY(var(--mb-ry, 0deg)) scale(var(--mb-press, 1));
    transition: transform 380ms var(--mb-spring);
  }
  @supports (transition-timing-function: linear(0, 1)) {
    ${CARD} { --mb-spring: linear(0, 0.0603, 0.2033, 0.3821, 0.5633, 0.7258, 0.8584, 0.9574, 1.0242, 1.0634, 1.0809,
      1.0828, 1.0747, 1.0613, 1.046, 1.0313, 1.0186, 1.0085, 1.0012, 0.9965, 0.994, 0.9931, 0.9933, 0.9941, 0.9953,
      0.9966, 0.9978, 0.9988, 1); }
  }
  ${CARD}[data-mb-tilting] { transition: transform 90ms linear; }
  ${CARD}[data-mb='wait'] { opacity: 0; transform: translate3d(0, 16px, 0) scale(0.97); transition: none; }
  ${CARD}[data-mb='in'] {
    transition: opacity 420ms cubic-bezier(0.22, 1, 0.36, 1) var(--mb-delay, 0ms),
      transform 760ms var(--mb-spring) var(--mb-delay, 0ms);
  }
  .mb-light, .mb-border { position: absolute; inset: 0; border-radius: inherit; pointer-events: none; }
  .mb-light {
    z-index: -1; /* above the card's own background, below its text */
    background: radial-gradient(320px circle at var(--mb-x, -999px) var(--mb-y, -999px), ${fade(0.16, '--mb-hot')});
  }
  .mb-border {
    z-index: 1; box-sizing: border-box; padding: 1px;
    background: radial-gradient(260px circle at var(--mb-x, -999px) var(--mb-y, -999px), ${fade(0.9, '--mb-near')});
    -webkit-mask: linear-gradient(#000 0 0) content-box, linear-gradient(#000 0 0); -webkit-mask-composite: xor;
    mask: linear-gradient(#000 0 0) content-box exclude, linear-gradient(#000 0 0);
  }`;
  document.head.appendChild(style);

  // give each new card its two layers and its spring-in, staggered left to right
  const setup = () => {
    let i = 0;
    document.querySelectorAll(CARD).forEach(card => {
      if (card.querySelector(':scope > .mb-light')) return;
      for (const cls of ['mb-light', 'mb-border']) {
        const d = document.createElement('div');
        d.className = cls;
        card.appendChild(d);
      }
      card.style.setProperty('--mb-delay', `${i++ * 70}ms`);
      card.dataset.mb = 'wait';
      setTimeout(() => { card.dataset.mb = 'in'; }, 30);
    });
  };
  new MutationObserver(setup).observe(document.body, { childList: true, subtree: true });
  setup();

  document.addEventListener('pointermove', e => {
    document.querySelectorAll(CARD).forEach(card => {
      const r = card.getBoundingClientRect();
      const x = e.clientX - r.left, y = e.clientY - r.top;
      // distance from the pointer to the card's edge (0 inside)
      const dx = Math.max(0, -x, x - r.width), dy = Math.max(0, -y, y - r.height);
      const inside = dx === 0 && dy === 0;
      card.style.setProperty('--mb-x', `${x}px`);
      card.style.setProperty('--mb-y', `${y}px`);
      card.style.setProperty('--mb-hot', inside ? 1 : 0);
      card.style.setProperty('--mb-near', Math.max(0, 1 - Math.hypot(dx, dy) / NEAR).toFixed(3));
      if (inside) {
        card.dataset.mbTilting = '';
        card.style.setProperty('--mb-rx', `${((0.5 - y / r.height) * 2 * TILT).toFixed(2)}deg`);
        card.style.setProperty('--mb-ry', `${((x / r.width - 0.5) * 2 * TILT).toFixed(2)}deg`);
      } else if ('mbTilting' in card.dataset) {
        delete card.dataset.mbTilting; // spring back flat
        card.style.setProperty('--mb-rx', '0deg');
        card.style.setProperty('--mb-ry', '0deg');
        card.style.setProperty('--mb-press', 1);
      }
    });
  }, { passive: true });

  document.addEventListener('pointerdown', e => {
    const card = e.target instanceof Element && e.target.closest(CARD);
    if (card) card.style.setProperty('--mb-press', 0.98);
  });
  document.addEventListener('pointerup', () =>
    document.querySelectorAll(CARD).forEach(c => c.style.setProperty('--mb-press', 1)));

  // a click anywhere on a card opens its dashboard (the card's own button does the work)
  document.addEventListener('click', e => {
    const card = e.target instanceof Element && e.target.closest(CARD);
    if (!card || e.target.closest('button')) return;
    const btn = card.querySelector('[class*="st-key-open_"] button'); // not the logo's fullscreen button
    if (btn) btn.click();
  });
})();
