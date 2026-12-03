// Light/dark theme switch: a sun that turns into a moon (sky and clouds by day, stars by night), from the CSS the user
// supplied, built in plain JavaScript. cardnav.js puts it in the menu bar via window.__themeSwitch(). Flipping it saves
// Streamlit's own theme choice (the same one its Settings menu saves) and reloads the page, so every part of the
// dashboard, the scripts' colors included, starts in the new theme.
// Note: Streamlit's sanitizer drops the whole script if its text contains a "<" right before a letter or "/" (a tag).
(function () {
  if (window.__themeSwitch) return; // runs once per page, however often Streamlit reruns
  const KEY = `stActiveTheme-${window.location.pathname}-v2`; // where Streamlit keeps the theme picked in Settings

  const style = document.createElement('style');
  style.textContent = `
  .theme-switch { --scale: 0.75; position: relative; display: inline-block; flex: none;
    width: calc(var(--scale) * 60px); height: calc(var(--scale) * 34px); }
  .card-nav[data-narrow] .theme-switch { --scale: 0.62; }
  .theme-switch__input { position: absolute; opacity: 0; width: 0; height: 0; }
  .theme-switch__slider { position: absolute; inset: 0; cursor: pointer; background-color: #2196f3; transition: 0.4s;
    z-index: 0; overflow: hidden; border-radius: calc(var(--scale) * 34px); }
  .theme-switch__input:checked + .theme-switch__slider { background-color: black; }
  .theme-switch__input:focus-visible + .theme-switch__slider { box-shadow: 0 0 0 2px #f97316; }
  .theme-switch__sun-moon { position: absolute; height: calc(var(--scale) * 26px); width: calc(var(--scale) * 26px);
    left: calc(var(--scale) * 4px); bottom: calc(var(--scale) * 4px); background-color: yellow; transition: 0.4s;
    border-radius: 50%; }
  .theme-switch__input:checked + .theme-switch__slider .theme-switch__sun-moon {
    transform: translateX(calc(var(--scale) * 26px)); background-color: white;
    animation: theme-switch-rotate 0.6s ease-in-out both; }
  @keyframes theme-switch-rotate { 0% { transform: translateX(calc(var(--scale) * 26px)) rotate(0); }
    100% { transform: translateX(calc(var(--scale) * 26px)) rotate(360deg); } }
  .theme-switch__slider svg { position: absolute; }
  .theme-switch__moon-dot { opacity: 0; transition: 0.4s; fill: gray; z-index: 4; }
  .theme-switch__input:checked + .theme-switch__slider .theme-switch__moon-dot { opacity: 1; }
  .theme-switch__ray { z-index: -1; fill: white; opacity: 10%; }
  .theme-switch__cloud { animation: theme-switch-cloud 6s infinite; }
  .theme-switch__cloud--light { fill: #eee; }
  .theme-switch__cloud--dark { fill: #ccc; animation-delay: 1s; }
  @keyframes theme-switch-cloud { 0% { transform: translateX(0); } 40% { transform: translateX(calc(var(--scale) * 4px)); }
    80% { transform: translateX(calc(var(--scale) * -4px)); } 100% { transform: translateX(0); } }
  .theme-switch__stars { position: absolute; inset: 0; transform: translateY(calc(var(--scale) * -32px)); opacity: 0;
    transition: 0.4s; }
  .theme-switch__input:checked + .theme-switch__slider .theme-switch__stars { transform: translateY(0); opacity: 1; }
  .theme-switch__star { fill: white; transition: 0.4s; animation: theme-switch-twinkle 2s infinite; }
  @keyframes theme-switch-twinkle { 0% { transform: scale(1); } 40% { transform: scale(1.2); }
    80% { transform: scale(0.8); } 100% { transform: scale(1); } }`;
  document.head.appendChild(style);

  const NS = 'http://www.w3.org/2000/svg';
  const s = v => `calc(var(--scale) * ${v}px)`;
  // one svg shape: a circle, or the four-point star; box = [left, top, width, height] in switch pixels
  const shape = (cls, box, star) => {
    const svg = document.createElementNS(NS, 'svg');
    svg.setAttribute('class', cls);
    svg.setAttribute('viewBox', star ? '0 0 20 20' : '0 0 100 100');
    Object.assign(svg.style, { left: box[0], top: box[1], width: box[2], height: box[3] });
    let p;
    if (star) {
      p = document.createElementNS(NS, 'path');
      p.setAttribute('d', 'M 0 10 C 10 10,10 10,0 10 C 10 10,10 10,10 20 C 10 10,10 10,20 10 C 10 10,10 10,10 0 C 10 10,10 10,0 10 Z');
    } else {
      p = document.createElementNS(NS, 'circle');
      p.setAttribute('cx', '50'); p.setAttribute('cy', '50'); p.setAttribute('r', '50');
    }
    svg.appendChild(p);
    return svg;
  };

  window.__themeSwitch = () => {
    const label = document.createElement('label');
    label.className = 'theme-switch';
    label.title = 'Light or dark theme';
    const input = document.createElement('input');
    input.type = 'checkbox';
    input.className = 'theme-switch__input';
    input.setAttribute('aria-label', 'Dark theme');
    // dark now? (dotfield.js copies Streamlit's background color onto the page body)
    const bg = getComputedStyle(document.body).backgroundColor.match(/[\d.]+/g) || [14, 17, 23];
    input.checked = (0.299 * bg[0] + 0.587 * bg[1] + 0.114 * bg[2]) / 255 <= 0.5;

    const slider = document.createElement('div');
    slider.className = 'theme-switch__slider';
    const sunMoon = document.createElement('div');
    sunMoon.className = 'theme-switch__sun-moon';
    sunMoon.append(
      shape('theme-switch__moon-dot', [s(10), s(3), s(6), s(6)]),
      shape('theme-switch__moon-dot', [s(2), s(10), s(10), s(10)]),
      shape('theme-switch__moon-dot', [s(16), s(18), s(3), s(3)]),
      shape('theme-switch__ray', [s(-8), s(-8), s(43), s(43)]),
      shape('theme-switch__ray', ['-50%', '-50%', s(55), s(55)]),
      shape('theme-switch__ray', [s(-18), s(-18), s(60), s(60)]),
      shape('theme-switch__cloud theme-switch__cloud--dark', [s(30), s(15), s(40), 'auto']),
      shape('theme-switch__cloud theme-switch__cloud--dark', [s(44), s(10), s(20), 'auto']),
      shape('theme-switch__cloud theme-switch__cloud--dark', [s(18), s(24), s(30), 'auto']),
      shape('theme-switch__cloud theme-switch__cloud--light', [s(36), s(18), s(40), 'auto']),
      shape('theme-switch__cloud theme-switch__cloud--light', [s(48), s(14), s(20), 'auto']),
      shape('theme-switch__cloud theme-switch__cloud--light', [s(22), s(26), s(30), 'auto'])
    );
    const stars = document.createElement('div');
    stars.className = 'theme-switch__stars';
    const star = (box, delay) => {
      const e = shape('theme-switch__star', box, true);
      e.style.animationDelay = delay;
      return e;
    };
    stars.append(star([s(3), s(2), s(20), 'auto'], '0.3s'), star([s(3), s(16), s(6), 'auto'], '0s'),
                 star([s(10), s(20), s(12), 'auto'], '0.6s'), star([s(18), s(0), s(18), 'auto'], '1.3s'));
    slider.append(sunMoon, stars);
    label.append(input, slider);

    input.addEventListener('change', () => {
      try { window.localStorage.setItem(KEY, JSON.stringify(input.checked ? 'Dark' : 'Light')); } catch (e) { return; }
      setTimeout(() => window.location.reload(), 450); // let the sun/moon finish its turn first
    });
    return label;
  };
})();
