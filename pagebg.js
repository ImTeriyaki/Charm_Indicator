// Page background: React Bits' Particles (https://reactbits.dev, MIT + Commons Clause) in plain JavaScript and raw
// WebGL (the original uses the OGL library): a slowly turning cloud of soft glowing particles in the dashboard's
// oranges on black, behind the whole page. The container and canvas use the CSS the user supplied; the container
// is pinned to the window so it fills the page behind everything.
// Streamlit paints its theme color on the app; that color moves to the page body (borderglow.js and themeswitch.js
// read it there), the app is made see-through so the particles show, and each widget box gets a mostly solid panel
// of the theme color so charts and text stay readable.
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

  const OPTIONS = {
    particleCount: 200,
    particleSpread: 10,
    speed: 0.1,
    particleColors: ['#f97316', '#ffb347', '#ffd8a8'], // the dashboard's oranges (React Bits' default is white)
    alphaParticles: true,   // soft-edged particles
    particleBaseSize: 100,
    sizeRandomness: 1,
    cameraDistance: 20,
    disableRotation: false,
  };

  const style = document.createElement('style');
  style.textContent = `
    [data-testid="stApp"], [data-testid="stAppViewContainer"], [data-testid="stMain"], [data-testid="stHeader"],
    [data-testid="stBottomBlockContainer"] { background: transparent !important; }
    [class*="st-key-widget_"] { background: rgba(${rgb.join(',')}, 0.92); }
    /* text that sits right on the black page (not inside a widget box) stays light, also in the light theme */
    ${isLight ? `[data-testid="stMain"] :is([data-testid="stCaptionContainer"], [data-testid="stMarkdownContainer"] p):not([class*="st-key-widget_"] *, button *, [data-testid="stSidebar"] *) { color: #e5e7eb !important; }` : ''}
    .chip { background: color-mix(in srgb, var(--c) 14%, rgb(${rgb.join(',')})) !important; }
    /* the user's CSS */
    .particles-container { position: relative; width: 100%; height: 100%; overflow: hidden; }
    .particles-canvas { position: absolute; inset: 0; display: block; width: 100%; height: 100%; }
    /* pinned behind the whole page, on black */
    .particles-container.page-bg { position: fixed; inset: 0; z-index: -1; pointer-events: none; background: #000; }`;
  document.head.appendChild(style);

  const box = document.createElement('div');
  box.className = 'particles-container page-bg';
  box.setAttribute('aria-hidden', 'true');
  const canvas = document.createElement('canvas');
  canvas.className = 'particles-canvas';
  box.appendChild(canvas);
  document.body.prepend(box);

  const gl = canvas.getContext('webgl', { alpha: true, premultipliedAlpha: false, antialias: false });
  if (!gl) return; // no WebGL: the black stays

  const VERT = `
    attribute vec3 position;
    attribute vec4 random;
    attribute vec3 color;
    uniform mat4 modelMatrix;
    uniform mat4 viewMatrix;
    uniform mat4 projectionMatrix;
    uniform float uTime;
    uniform float uSpread;
    uniform float uBaseSize;
    uniform float uSizeRandomness;
    varying vec4 vRandom;
    varying vec3 vColor;
    void main() {
      vRandom = random;
      vColor = color;
      vec3 pos = position * uSpread;
      pos.z *= 10.0;
      vec4 mPos = modelMatrix * vec4(pos, 1.0);
      float t = uTime;
      mPos.x += sin(t * random.z + 6.28 * random.w) * mix(0.1, 1.5, random.x);
      mPos.y += sin(t * random.y + 6.28 * random.x) * mix(0.1, 1.5, random.w);
      mPos.z += sin(t * random.w + 6.28 * random.y) * mix(0.1, 1.5, random.z);
      vec4 mvPos = viewMatrix * mPos;
      gl_PointSize = (uBaseSize * (1.0 + uSizeRandomness * (random.x - 0.5))) / length(mvPos.xyz);
      gl_Position = projectionMatrix * mvPos;
    }`;
  const FRAG = `
    precision highp float;
    uniform float uTime;
    uniform float uAlphaParticles;
    varying vec4 vRandom;
    varying vec3 vColor;
    void main() {
      vec2 uv = gl_PointCoord.xy;
      float d = length(uv - vec2(0.5));
      if (uAlphaParticles > 0.5) {
        float circle = smoothstep(0.5, 0.4, d) * 0.8;
        gl_FragColor = vec4(vColor + 0.2 * sin(uv.yxx + uTime + vRandom.y * 6.28), circle);
      } else {
        if (d > 0.5) discard;
        gl_FragColor = vec4(vColor + 0.2 * sin(uv.yxx + uTime + vRandom.y * 6.28), 1.0);
      }
    }`;
  const shader = (type, src) => { const s = gl.createShader(type); gl.shaderSource(s, src); gl.compileShader(s); return s; };
  const prog = gl.createProgram();
  gl.attachShader(prog, shader(gl.VERTEX_SHADER, VERT));
  gl.attachShader(prog, shader(gl.FRAGMENT_SHADER, FRAG));
  gl.linkProgram(prog);
  if (!gl.getProgramParameter(prog, gl.LINK_STATUS)) return;
  gl.useProgram(prog);

  // particles: random points inside a unit sphere, each with 4 random numbers and one of the colors
  const n = OPTIONS.particleCount;
  const pos = new Float32Array(n * 3), rnd = new Float32Array(n * 4), col = new Float32Array(n * 3);
  const hex = h => { const v = parseInt(h.slice(1), 16); return [(v >> 16 & 255) / 255, (v >> 8 & 255) / 255, (v & 255) / 255]; };
  const palette = OPTIONS.particleColors.map(hex);
  for (let i = 0; i !== n; i++) {
    let x, y, z, len;
    do { x = Math.random() * 2 - 1; y = Math.random() * 2 - 1; z = Math.random() * 2 - 1; len = x * x + y * y + z * z; }
    while (len > 1 || len === 0);
    const r = Math.cbrt(Math.random());
    pos.set([x * r, y * r, z * r], i * 3);
    rnd.set([Math.random(), Math.random(), Math.random(), Math.random()], i * 4);
    col.set(palette[Math.floor(Math.random() * palette.length)], i * 3);
  }
  const attr = (name, data, size) => {
    const b = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, b);
    gl.bufferData(gl.ARRAY_BUFFER, data, gl.STATIC_DRAW);
    const loc = gl.getAttribLocation(prog, name);
    gl.enableVertexAttribArray(loc);
    gl.vertexAttribPointer(loc, size, gl.FLOAT, false, 0, 0);
  };
  attr('position', pos, 3);
  attr('random', rnd, 4);
  attr('color', col, 3);
  const u = name => gl.getUniformLocation(prog, name);
  gl.uniform1f(u('uSpread'), OPTIONS.particleSpread);
  gl.uniform1f(u('uBaseSize'), OPTIONS.particleBaseSize);
  gl.uniform1f(u('uSizeRandomness'), OPTIONS.sizeRandomness);
  gl.uniform1f(u('uAlphaParticles'), OPTIONS.alphaParticles ? 1 : 0);
  // camera 20 units back, looking at the middle (column-major 4x4 matrices)
  gl.uniformMatrix4fv(u('viewMatrix'), false, new Float32Array([1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0, 0, 0, -OPTIONS.cameraDistance, 1]));
  gl.enable(gl.BLEND);
  gl.blendFunc(gl.SRC_ALPHA, gl.ONE_MINUS_SRC_ALPHA);
  gl.disable(gl.DEPTH_TEST);
  gl.clearColor(0, 0, 0, 0);

  // 15-degree perspective camera, like the original
  const resize = () => {
    const dpr = 1; // 1x is plenty for soft specks, and a sharp screen would draw 4x the pixels every frame
    const w = box.clientWidth, h = box.clientHeight;
    canvas.width = Math.max(1, Math.round(w * dpr));
    canvas.height = Math.max(1, Math.round(h * dpr));
    gl.viewport(0, 0, canvas.width, canvas.height);
    const f = 1 / Math.tan((15 * Math.PI / 180) / 2), aspect = w / Math.max(1, h), near = 0.1, far = 100;
    gl.uniformMatrix4fv(u('projectionMatrix'), false, new Float32Array([
      f / aspect, 0, 0, 0, 0, f, 0, 0, 0, 0, (far + near) / (near - far), -1, 0, 0, (2 * far * near) / (near - far), 0]));
  };
  window.addEventListener('resize', resize);
  resize();

  // model rotation: Euler X, then Y, then Z (as OGL's default order), column-major
  const model = (ax, ay, az) => {
    const [cx, sx, cy, sy, cz, sz] = [Math.cos(ax), Math.sin(ax), Math.cos(ay), Math.sin(ay), Math.cos(az), Math.sin(az)];
    return new Float32Array([
      cy * cz, cx * sz + sx * sy * cz, sx * sz - cx * sy * cz, 0,
      -cy * sz, cx * cz - sx * sy * sz, sx * cz + cx * sy * sz, 0,
      sy, -sx * cy, cx * cy, 0,
      0, 0, 0, 1]);
  };

  const reduced = window.matchMedia && window.matchMedia('(prefers-reduced-motion: reduce)').matches;
  // 30 frames a second: half the work of 60, and the slow drift looks the same
  let last = performance.now(), elapsed = 0, rz = 0;
  const frame = now => {
    if (!reduced) requestAnimationFrame(frame); // a still frame for people who turned motion off
    if (now - last < 32 && elapsed) return;
    const delta = Math.min(now - last, 100);
    last = now;
    elapsed += delta * OPTIONS.speed;
    gl.uniform1f(u('uTime'), elapsed * 0.001);
    if (!OPTIONS.disableRotation) rz += 0.01 * OPTIONS.speed;
    gl.uniformMatrix4fv(u('modelMatrix'), false, OPTIONS.disableRotation ? model(0, 0, 0)
      : model(Math.sin(elapsed * 0.0002) * 0.1, Math.cos(elapsed * 0.0005) * 0.15, rz));
    gl.clear(gl.COLOR_BUFFER_BIT);
    gl.drawArrays(gl.POINTS, 0, n);
  };
  requestAnimationFrame(frame);
})();
