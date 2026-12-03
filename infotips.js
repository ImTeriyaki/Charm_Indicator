// Little "i" info icons: hover one (or tap it on a phone) to read what an indicator means and how price tends to
// behave at it. app.py puts the icons on tile labels and widget titles (class "info-i", the text in data-tip); this
// script draws one shared tooltip for all of them and also adds an icon to each chart-line toggle button.
// Note: Streamlit's sanitizer drops the whole script if its text contains a "<" right before a letter or "/" (a tag).
(function () {
  if (window.__infoTips) return; // runs once per page, however often Streamlit reruns
  window.__infoTips = true;

  const style = document.createElement('style');
  style.textContent = `
  .info-i { display: inline-flex; align-items: center; justify-content: center; width: 14px; height: 14px;
    margin-left: 5px; border-radius: 50%; border: 1px solid currentColor; box-sizing: border-box;
    font: italic 700 9.5px/1 Georgia, serif; vertical-align: 1px; opacity: 0.55; cursor: help !important;
    flex-shrink: 0; transition: opacity 0.15s, color 0.15s; }
  .info-i:hover, .info-i:focus-visible, .info-i[data-open] { opacity: 1; color: #f97316; outline: none; }
  .info-tip { position: fixed; z-index: 2147483646; max-width: 300px; padding: 9px 12px; border-radius: 10px;
    font: 13px/1.45 "Source Sans Pro", sans-serif; white-space: pre-line; pointer-events: none;
    color: #f4f4f5; background: rgba(24, 24, 27, 0.96); box-shadow: 0 0 0 1px rgba(249, 115, 22, 0.45),
    0 8px 24px rgba(0, 0, 0, 0.35); opacity: 0; transition: opacity 0.12s; }
  .info-tip.on { opacity: 1; }`;
  document.head.appendChild(style);

  const tip = document.createElement('div');
  tip.className = 'info-tip';
  tip.setAttribute('role', 'tooltip');
  document.body.appendChild(tip);
  let current = null;

  const show = icon => {
    if (current && current !== icon) delete current.dataset.open;
    current = icon;
    icon.dataset.open = '';
    tip.textContent = icon.dataset.tip;
    tip.classList.add('on');
    // below the icon, centered on it, kept on screen; above it when there is no room below
    const r = icon.getBoundingClientRect(), w = tip.offsetWidth, h = tip.offsetHeight;
    const left = Math.min(window.innerWidth - w - 8, Math.max(8, r.left + r.width / 2 - w / 2));
    const top = r.bottom + 8 + h > window.innerHeight ? r.top - h - 8 : r.bottom + 8;
    tip.style.left = `${left}px`;
    tip.style.top = `${Math.max(8, top)}px`;
  };
  const hide = () => {
    if (current) delete current.dataset.open;
    current = null;
    tip.classList.remove('on');
  };
  const iconOf = t => (t instanceof Element ? t.closest('.info-i[data-tip]') : null);

  document.addEventListener('pointerover', e => { const i = iconOf(e.target); if (i) show(i); });
  document.addEventListener('pointerout', e => { if (iconOf(e.target) && !iconOf(e.relatedTarget)) hide(); });
  document.addEventListener('focusin', e => { const i = iconOf(e.target); if (i) show(i); });
  document.addEventListener('focusout', e => { if (iconOf(e.target)) hide(); });
  // a click on an icon only opens its tip (on a phone there is no hover); it doesn't press the button it sits in
  document.addEventListener('click', e => {
    const i = iconOf(e.target);
    if (i) { e.preventDefault(); e.stopPropagation(); current === i && tip.classList.contains('on') ? hide() : show(i); }
    else hide();
  }, true);
  window.addEventListener('scroll', hide, { passive: true, capture: true });

  // the chart-line toggles are Streamlit buttons: give each one an icon, with its text from the widget title's
  // data-lines (a JSON map of button name to explanation)
  const decorate = () => {
    const src = document.querySelector('[data-lines]');
    if (!src) return;
    let tips;
    try { tips = JSON.parse(src.dataset.lines); } catch (err) { return; }
    document.querySelectorAll('[class*="st-key-shown_lines"] button').forEach(b => {
      if (b.querySelector('.info-i')) return;
      const name = b.textContent.trim();
      if (!tips[name]) return;
      const i = document.createElement('span');
      i.className = 'info-i';
      i.textContent = 'i';
      i.dataset.tip = tips[name];
      i.setAttribute('aria-label', `What ${name} means`);
      (b.querySelector('p') || b).appendChild(i);
    });
  };
  new MutationObserver(decorate).observe(document.body, { childList: true, subtree: true });
  decorate();
})();
