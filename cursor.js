// Stardust cursor (from the CSS the user supplied): a twinkling star with a trail of four smaller sparkles that
// follows the mouse over the whole page, in place of the arrow. Mouse and trackpad only; touch screens keep theirs.
// Note: Streamlit's sanitizer drops the whole script if its text contains a "<" right before a letter or "/" (a tag).
(function () {
  if (window.__stardust || !window.matchMedia('(hover: hover) and (pointer: fine)').matches) return;
  window.__stardust = true;

  const style = document.createElement('style');
  style.textContent = `
  /* colour tokens: --ink-2 the star, --ink-3 spare accent (the dashboard's orange instead of the original magenta) */
  :root { --ink-2: #f97316; --ink-3: #ffb347; }
  html.cur-on, html.cur-on * { cursor: none !important; }
  .cur-layer { position: fixed; inset: 0; z-index: 2147483647; pointer-events: none; opacity: 0;
    transition: opacity 0.2s; --x: -100px; --y: -100px; }
  .cur-layer.is-active { opacity: 1; }
  /* each star rides a wrapper that moves with transform (the GPU), not left/top, which would make the browser lay
     out the page on every mouse move */
  .cur-layer .cur-pos { position: absolute; left: 0; top: 0; will-change: transform;
    transform: translate3d(var(--x), var(--y), 0);
    transition: transform calc(0.1s + var(--i) * 0.07s) cubic-bezier(0.22, 1, 0.36, 1); }
  .cur-layer .cur-pos:first-child { transition-duration: 0s; } /* the lead star sits right on the pointer */
  .cur-layer .cursor {
    position: absolute; left: 0; top: 0;
    width: calc(15px - var(--i) * 2px); height: calc(15px - var(--i) * 2px);
    background: var(--ink-2);
    clip-path: polygon(50% 0, 61% 39%, 100% 50%, 61% 61%, 50% 100%, 39% 61%, 0 50%, 39% 39%);
    transform: translate(-50%, -50%);
    opacity: calc(1 - var(--i) * 0.16);
    animation: cur-twinkle 1.2s ease-in-out infinite; animation-delay: calc(var(--i) * 0.15s);
  }
  @keyframes cur-twinkle {
    0%, 100% { transform: translate(-50%, -50%) scale(1) rotate(0); }
    50%      { transform: translate(-50%, -50%) scale(0.55) rotate(45deg); }
  }`;
  document.head.appendChild(style);

  const layer = document.createElement('div');
  layer.className = 'cur-layer';
  layer.setAttribute('aria-hidden', 'true');
  for (let i = 0; i !== 5; i++) {
    const star = document.createElement('i');
    star.className = 'cursor';
    const pos = document.createElement('b');
    pos.className = 'cur-pos';
    pos.style.setProperty('--i', i);
    star.style.setProperty('--i', i);
    pos.appendChild(star);
    layer.appendChild(pos);
  }
  document.body.appendChild(layer);
  document.documentElement.classList.add('cur-on');

  document.addEventListener('pointermove', e => {
    if (e.pointerType !== 'mouse') return;
    layer.style.setProperty('--x', `${e.clientX}px`);
    layer.style.setProperty('--y', `${e.clientY}px`);
    // shortcut: charts and the search box are frames, which keep their own arrow; the stars hide over them
    layer.classList.toggle('is-active', !(e.target instanceof HTMLIFrameElement));
  }, { passive: true });
  // off the page or into a frame (the page gets no moves from inside one): hide
  const away = t => !t || t instanceof HTMLIFrameElement;
  document.addEventListener('pointerout', e => { if (away(e.relatedTarget)) layer.classList.remove('is-active'); });
  document.addEventListener('pointerover', e => { if (away(e.target)) layer.classList.remove('is-active'); });
  window.addEventListener('blur', () => layer.classList.remove('is-active')); // focus moved into a frame
})();
