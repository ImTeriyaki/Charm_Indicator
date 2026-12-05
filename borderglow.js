// Orange edge glow on the widget boxes: React Bits' BorderGlow (https://reactbits.dev, MIT + Commons Clause), its
// CSS as given, driven by plain JavaScript. The glowing edge follows the cursor and is brightest on the side
// nearest it. Streamlit's own elements only get two CSS variables; the outer glow is one overlay of our own.
// Note: Streamlit's sanitizer drops the whole script if its text contains a "<" right before a letter or "/" (a tag).
(function () {
  if (window.__borderGlow) return; // runs once per page, however often Streamlit reruns
  window.__borderGlow = true;

  const CARD = '[class*="st-key-widget_"]:not([class*="st-key-widget_home_"])'; // the dashboard's widget boxes (home cards get magicbento.js)
  const ORANGE = [
    'radial-gradient(at 80% 55%, hsla(28, 100%, 62%, 1) 0px, transparent 50%)',
    'radial-gradient(at 69% 34%, hsla(14, 100%, 60%, 1) 0px, transparent 50%)',
    'radial-gradient(at 8% 6%, hsla(40, 100%, 66%, 1) 0px, transparent 50%)',
    'radial-gradient(at 41% 38%, hsla(22, 100%, 58%, 1) 0px, transparent 50%)',
    'radial-gradient(at 86% 85%, hsla(34, 100%, 64%, 1) 0px, transparent 50%)',
    'radial-gradient(at 82% 18%, hsla(46, 100%, 62%, 1) 0px, transparent 50%)',
    'radial-gradient(at 51% 4%, hsla(8, 100%, 62%, 1) 0px, transparent 50%)'
  ];
  const GLOW = 'hsl(28deg 100% 64%';
  const vars = `
    --edge-proximity: 0; --cursor-angle: 45deg; --edge-sensitivity: 30;
    --color-sensitivity: calc(var(--edge-sensitivity) + 20); --glow-padding: 40px; --cone-spread: 25;
    ${ORANGE.map((g, i) => `--gradient-${['one', 'two', 'three', 'four', 'five', 'six', 'seven'][i]}: ${g};`).join('\n    ')}
    --gradient-base: linear-gradient(#ff8a3d 0 100%);
    --glow-color: ${GLOW} / 100%); --glow-color-60: ${GLOW} / 60%); --glow-color-50: ${GLOW} / 50%);
    --glow-color-40: ${GLOW} / 40%); --glow-color-30: ${GLOW} / 30%); --glow-color-20: ${GLOW} / 20%);
    --glow-color-10: ${GLOW} / 10%);`;

  // the border layer paints the gradient everywhere and covers the inside with the card color, so that color must
  // be solid: the page's background (pagebg.js copies Streamlit's theme color onto the page body)
  const cardBg = getComputedStyle(document.body).backgroundColor || 'rgb(14, 17, 23)';
  const style = document.createElement('style');
  style.textContent = `
  ${CARD} { ${vars} --card-bg: ${cardBg}; position: relative; isolation: isolate; }
  ${CARD}::before, ${CARD}::after {
    content: ""; position: absolute; inset: 0; border-radius: inherit; pointer-events: none;
    transition: opacity 0.25s ease-out; z-index: -1;
  }
  ${CARD}:not(:hover)::before, ${CARD}:not(:hover)::after { opacity: 0 !important; transition: opacity 0.75s ease-in-out; }

  /* colored mesh-gradient border */
  ${CARD}::before {
    border: 1px solid transparent;
    background:
      linear-gradient(var(--card-bg) 0 100%) padding-box,
      linear-gradient(rgb(255 255 255 / 0%) 0% 100%) border-box,
      var(--gradient-one) border-box, var(--gradient-two) border-box, var(--gradient-three) border-box,
      var(--gradient-four) border-box, var(--gradient-five) border-box, var(--gradient-six) border-box,
      var(--gradient-seven) border-box, var(--gradient-base) border-box;
    opacity: calc((var(--edge-proximity) - var(--color-sensitivity)) / (100 - var(--color-sensitivity)));
    mask-image: conic-gradient(from var(--cursor-angle) at center,
      black calc(var(--cone-spread) * 1%), transparent calc((var(--cone-spread) + 15) * 1%),
      transparent calc((100 - var(--cone-spread) - 15) * 1%), black calc((100 - var(--cone-spread)) * 1%));
  }

  /* colored mesh-gradient fill near the edges */
  ${CARD}::after {
    border: 1px solid transparent;
    background:
      var(--gradient-one) padding-box, var(--gradient-two) padding-box, var(--gradient-three) padding-box,
      var(--gradient-four) padding-box, var(--gradient-five) padding-box, var(--gradient-six) padding-box,
      var(--gradient-seven) padding-box, var(--gradient-base) padding-box;
    mask-image:
      linear-gradient(to bottom, black, black),
      radial-gradient(ellipse at 50% 50%, black 40%, transparent 65%),
      radial-gradient(ellipse at 66% 66%, black 5%, transparent 40%),
      radial-gradient(ellipse at 33% 33%, black 5%, transparent 40%),
      radial-gradient(ellipse at 66% 33%, black 5%, transparent 40%),
      radial-gradient(ellipse at 33% 66%, black 5%, transparent 40%),
      conic-gradient(from var(--cursor-angle) at center, transparent 5%, black 15%, black 85%, transparent 95%);
    mask-composite: subtract, add, add, add, add, add;
    opacity: calc(var(--fill-opacity, 0.35) * (var(--edge-proximity) - var(--color-sensitivity)) / (100 - var(--color-sensitivity)));
    mix-blend-mode: soft-light;
  }

  /* outer glow: one overlay that sits over whichever box is hovered */
  #border-glow-light {
    ${vars}
    position: fixed; pointer-events: none; z-index: 999990; display: none;
    mask-image: conic-gradient(from var(--cursor-angle) at center, black 2.5%, transparent 10%, transparent 90%, black 97.5%);
    opacity: calc((var(--edge-proximity) - var(--edge-sensitivity)) / (100 - var(--edge-sensitivity)));
    mix-blend-mode: plus-lighter;
  }
  #border-glow-light.light-theme { mix-blend-mode: normal; }
  #border-glow-light::before {
    content: ""; position: absolute; inset: var(--glow-padding); border-radius: inherit;
    box-shadow:
      inset 0 0 0 1px var(--glow-color), inset 0 0 1px 0 var(--glow-color-60), inset 0 0 3px 0 var(--glow-color-50),
      inset 0 0 6px 0 var(--glow-color-40), inset 0 0 15px 0 var(--glow-color-30),
      inset 0 0 25px 2px var(--glow-color-20), inset 0 0 50px 2px var(--glow-color-10),
      0 0 1px 0 var(--glow-color-60), 0 0 3px 0 var(--glow-color-50), 0 0 6px 0 var(--glow-color-40),
      0 0 15px 0 var(--glow-color-30), 0 0 25px 2px var(--glow-color-20), 0 0 50px 2px var(--glow-color-10);
  }`;
  document.head.appendChild(style);

  const light = document.createElement('div');
  light.id = 'border-glow-light';
  document.body.appendChild(light);
  const bg = getComputedStyle(document.body).backgroundColor.match(/[\d.]+/g) || [14, 17, 23];
  if ((0.299 * bg[0] + 0.587 * bg[1] + 0.114 * bg[2]) / 255 > 0.5) light.classList.add('light-theme');

  // edge proximity, as in BorderGlow: 0 at the center of the box, 100 on its edge, toward the cursor
  let card = null, px = 0, py = 0, queued = false;
  const update = () => {
    queued = false;
    if (!card || !card.isConnected) { light.style.display = 'none'; return; }
    const r = card.getBoundingClientRect();
    const dx = px - (r.left + r.width / 2), dy = py - (r.top + r.height / 2);
    const kx = dx ? (r.width / 2) / Math.abs(dx) : Infinity;
    const ky = dy ? (r.height / 2) / Math.abs(dy) : Infinity;
    const proximity = Math.min(1, Math.max(0, 1 / Math.min(kx, ky))) * 100;
    const angle = (Math.atan2(dy, dx) * 180) / Math.PI + 90;
    for (const el of [card, light]) {
      el.style.setProperty('--edge-proximity', proximity.toFixed(2));
      el.style.setProperty('--cursor-angle', `${angle.toFixed(2)}deg`);
    }
    const pad = 40;
    Object.assign(light.style, {
      display: 'block', left: `${r.left - pad}px`, top: `${r.top - pad}px`,
      width: `${r.width + 2 * pad}px`, height: `${r.height + 2 * pad}px`,
      borderRadius: getComputedStyle(card).borderRadius
    });
  };
  const queue = () => { if (!queued) { queued = true; requestAnimationFrame(update); } }; // once per frame
  document.addEventListener('pointermove', e => {
    px = e.clientX; py = e.clientY;
    // the innermost widget box under the pointer (boxes are not nested, so the first match wins)
    card = e.target instanceof Element ? e.target.closest(CARD) : null;
    queue();
  }, { passive: true });
  document.documentElement.addEventListener('pointerleave', () => { card = null; queue(); });
  window.addEventListener('scroll', queue, { capture: true, passive: true });
})();
