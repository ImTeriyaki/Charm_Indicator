// Page background: a grid of fine dashed orange lines, 20 px apart, on black (the CSS the user supplied, recolored
// from lavender and blue), slightly blurred, on a fixed layer behind the whole page. Still: nothing moves.
// Streamlit paints its theme color on the app; that color moves to the page body (borderglow.js and themeswitch.js
// read it there), the app is made see-through so the pattern shows, and each widget box gets a mostly solid panel of
// the theme color so charts and text stay readable.
// Note: Streamlit's sanitizer drops the whole script if its text contains a "<" right before a letter or "/" (a tag).
(function () {
  if (window.__pageBg) return; // Streamlit re-runs this script on every rerun: start once per page
  window.__pageBg = true;

  // shortcut: reads the theme once at page load; switching theme reloads the page (themeswitch.js)
  const app = document.querySelector('[data-testid="stApp"]');
  let bg = (app && getComputedStyle(app).backgroundColor) || '';
  if (!bg || /rgba\(.*,\s*0\)$/.test(bg) || bg === 'transparent') bg = 'rgb(14, 17, 23)'; // Streamlit's dark default
  const rgb = (bg.match(/[\d.]+/g) || [14, 17, 23]).slice(0, 3).map(Number);
  const isLight = (0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]) / 255 > 0.5;
  document.body.style.backgroundColor = bg;
  const style = document.createElement('style');
  style.textContent = `
    [data-testid="stApp"], [data-testid="stAppViewContainer"], [data-testid="stMain"], [data-testid="stHeader"],
    [data-testid="stBottomBlockContainer"] { background: transparent !important; }
    [class*="st-key-widget_"] { background: rgba(${rgb.join(',')}, 0.92); }
    /* text that sits right on the black page (not inside a widget box) stays light, also in the light theme */
    ${isLight ? `[data-testid="stMain"] :is([data-testid="stCaptionContainer"], [data-testid="stMarkdownContainer"] p):not([class*="st-key-widget_"] *, button *, [data-testid="stSidebar"] *) { color: #e5e7eb !important; }` : ''}
    .chip { background: color-mix(in srgb, var(--c) 14%, rgb(${rgb.join(',')})) !important; }
    body::before {
      content: ""; position: fixed; inset: -4px; z-index: -1; pointer-events: none; /* -4px: the blur has no pale edge */
      background-color: #000;
      opacity: 0.8;
      background-image: repeating-linear-gradient(to right, transparent 0, transparent 1.6666666666666667px, #000 1.6666666666666667px, #000 5px, transparent 5px, transparent 6.666666666666667px),
        repeating-linear-gradient(to bottom, transparent 0, transparent 1.6666666666666667px, #000 1.6666666666666667px, #000 5px, transparent 5px, transparent 6.666666666666667px),
        linear-gradient(to bottom, #f97316 0.6px, transparent 0.6px),
        linear-gradient(to right, #f97316 0.6px, transparent 0.6px);
      background-size: 100% 100%, 100% 100%, 20px 20px, 20px 20px;
      background-position: 0 0, 0 0, 0 -0.2px, -0.2px 0;
      filter: blur(0.6px);
    }`;
  document.head.appendChild(style);
})();
