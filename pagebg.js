// Page background: a blue polka-dot pattern (the CSS the user supplied: #E5E5F7 with #444CF7 dots, 20 px apart,
// every other row shifted, at 80% opacity), on a fixed layer behind the whole page.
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
  document.body.style.backgroundColor = bg;
  const style = document.createElement('style');
  style.textContent = `
    [data-testid="stApp"], [data-testid="stAppViewContainer"], [data-testid="stMain"], [data-testid="stHeader"],
    [data-testid="stBottomBlockContainer"] { background: transparent !important; }
    [class*="st-key-widget_"] { background: rgba(${rgb.join(',')}, 0.92); }
    /* white under the pattern, so its 80% opacity shows a light lavender in both themes, as the CSS intends */
    body::after { content: ""; position: fixed; inset: 0; z-index: -2; pointer-events: none; background: #fff; }
    /* text that sits right on the light pattern (not inside a widget box) gets a dark color, and the status labels
       a solid backing, so they stay readable in the dark theme too */
    [data-testid="stMain"] :is([data-testid="stCaptionContainer"], [data-testid="stMarkdownContainer"] p):not([class*="st-key-widget_"] *, button *, [data-testid="stSidebar"] *) { color: #312e81 !important; }
    .chip { background: color-mix(in srgb, var(--c) 14%, rgb(${rgb.join(',')})) !important; }
    body::before {
      content: ""; position: fixed; inset: 0; z-index: -1; pointer-events: none;
      background-color: #E5E5F7;
      opacity: 0.8;
      background-image: radial-gradient(#444CF7 1.5px, transparent 1.5px), radial-gradient(#444CF7 1.5px, #E5E5F7 1.5px);
      background-size: 20px 20px;
      background-position: 0 0, 10px 10px;
    }`;
  document.head.appendChild(style);
})();
