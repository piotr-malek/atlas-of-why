const fresh = new URL(import.meta.url).search;
const { calm, el, rgb, mix, stage } = await import(`./stage.js${fresh}`);
export const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
export const ease = (v) => { const t = clamp(v); return t * t * (3 - 2 * t); };
const { WATER } = await import(`./style.js${fresh}`);
export { WATER };
export const font = (c, size, bold = true) => (c.font = `${bold ? 600 : 400} ${size}px Inter, system-ui, sans-serif`);
export { el, rgb, mix, calm };

/** The benchmark's frame: one fixed question, one picture that plays once, play and slider, numbers at the end. */
export function shell(root, v) {
  let trip = calm.matches ? 1 : 0, chosen = 0, playing = !calm.matches, time = 0, step = -2, speak;
  const canvas = el('canvas', { role: 'img', tabIndex: 0 }), said = el('p', { className: 'said', role: 'status' });
  const words = () => (typeof v.result === 'function' ? v.result() : v.result), result = el('p', { className: 'result', innerHTML: words() }), about = el('details');
  about.innerHTML = `<summary>How this works, and what it leaves out</summary>${v.about}`;
  const play = el('button', { className: 'main', onclick: () => { if (calm.matches) trip = trip >= 1 ? 0 : 1; else { if (trip >= 1) trip = 0; playing = !playing; } tell(); run.ask(); } });
  const slide = el('input', { type: 'range', min: 0, max: 1000, step: 5, 'aria-label': 'Move through the story', oninput: () => { playing = false; trip = slide.value / 1000; tell(); run.ask(); } });
  // choices: buttons above the picture; pick(i) changes the scene and returns the moment to play on from
  const again = (from) => { describe(); step = -2; trip = calm.matches ? 1 : Math.min(trip, from); playing = !calm.matches; tell(); run.ask(); };
  const parts = (v.choices ?? []).map((name, i) => el('button', { textContent: name, onclick: () => { chosen = i; again(v.pick(i)); } }));
  root.className = 'play';
  root.append(el('div', { className: 'head' }, el('p', { className: 'kicker', textContent: 'Watch and try' }), el('h3', { textContent: v.title })),
    el('p', { className: 'task', textContent: v.task }), ...(parts.length ? [el('div', { className: 'tabs' }, ...parts)] : []), el('div', { className: 'stage' }, canvas), el('div', { className: 'trip' }, play, slide), ...(v.extra ? [v.extra] : []), result, said, about);
  // a label with when() shows only while that is true: it belongs to one of the choices
  const labels = () => v.labels.filter((l) => l.when?.() ?? true);
  const describe = () => canvas.setAttribute('aria-label', `${labels().map((l) => l.text.join('. ')).join('. ')}. ${result.textContent}`);
  describe();
  function tell() {
    slide.value = Math.round(trip * 1000);
    play.textContent = playing ? 'Pause' : trip >= 1 ? 'Play again' : 'Play';
    result.style.visibility = trip >= 1 ? '' : 'hidden';
    if (typeof v.result === 'function') result.innerHTML = words();
    v.ended?.(trip >= 1);
    for (const [i, b] of parts.entries()) b.setAttribute('aria-pressed', String(i === chosen));
    const list = labels(), now = list.findLastIndex((l) => trip >= l.from);
    if (now === step) return;
    step = now;
    clearTimeout(speak);
    speak = setTimeout(() => (said.textContent = now < 0 ? '' : list[now].text.join('. ')), 500);
  }
  const run = stage(canvas, v.height, (c, w, h, dt) => {
    time += dt;
    if (playing && dt) { trip = Math.min(1, trip + dt / v.seconds); if (trip >= 1) playing = false; tell(); }
    c.textBaseline = 'alphabetic';
    v.draw(c, w, h, trip, time);
    const small = w < (v.phone ?? 480), boxes = [];
    for (const l of labels()) { const seen = clamp((trip - l.from) / (v.fade ?? 0.025)) * (l.until ? clamp((l.until - trip) / 0.01) : 1); if (seen) boxes.push([l.text[0], box(c, w, small, l.text, l.place(w, h, small, trip), seen), seen]); }
    canvas.story = labels().map((l) => [l.from * v.seconds, (l.until ?? 1) * v.seconds, l.text]); // with canvas.layout
    canvas.layout = { h, boxes, keep: v.keep?.(w, h, trip) ?? [] }; // read by tools/check_labels.py
  });
  v.ready?.(() => run.ask(), again);
  tell();
  return () => { run.stop(); clearTimeout(speak); };
}

/** A label: x is its middle; bottom or top fixes its height; to is the spot it speaks about. */
function box(c, w, small, parts, at, seen) {
  const size = small ? 12.5 : 14.5, line = Math.round(size * 1.28), pad = small ? 6 : 10, most = at.wide ?? (small ? 104 : 205), rows = [];
  parts.forEach((part, j) => {
    font(c, size, j === 0);
    let row = '';
    for (const word of part.split(' ')) { const next = row ? `${row} ${word}` : word; if (row && c.measureText(next).width > most - pad * 2) { rows.push([row, j === 0]); row = word; } else row = next; }
    rows.push([row, j === 0]);
  });
  const wide = Math.max(...rows.map(([t, bold]) => { font(c, size, bold); return c.measureText(t).width; })) + pad * 2, tall = rows.length * line + pad * 1.4;
  const x = clamp(at.x, wide / 2 + 5, w - wide / 2 - 5), top = Math.max(5, at.top ?? at.bottom - tall);
  c.globalAlpha = seen;
  if (at.to) {
    const from = [clamp(at.to[0], x - wide / 2 + 8, x + wide / 2 - 8), at.to[1] > top + tall ? top + tall : at.to[1] < top ? top : clamp(at.to[1], top, top + tall)];
    if (at.to[1] >= top && at.to[1] <= top + tall) from[0] = at.to[0] < x ? x - wide / 2 : x + wide / 2;
    c.strokeStyle = 'rgb(22 34 31 / .75)'; c.lineWidth = 1.5; c.beginPath(); c.moveTo(...from); c.lineTo(...at.to); c.stroke();
    c.fillStyle = '#16221f'; c.beginPath(); c.arc(...at.to, 3, 0, 7); c.fill();
  }
  c.fillStyle = 'rgb(255 255 255 / .95)'; c.beginPath(); c.roundRect(x - wide / 2, top, wide, tall, 8); c.fill();
  c.fillStyle = '#16221f'; c.textAlign = 'center';
  rows.forEach(([t, bold], j) => { font(c, size, bold); c.fillText(t, x, top + pad * 0.7 + line * (j + 0.78)); });
  c.globalAlpha = 1;
  return [x - wide / 2, top, wide, tall];
}

/** An arrowhead that rides on the front of the water. */
export function head(c, [x, y], angle, fill, line) {
  c.save(); c.translate(x, y); c.rotate(angle); c.beginPath(); c.moveTo(16, 0); c.lineTo(-9, -10); c.lineTo(-4, 0); c.lineTo(-9, 10); c.closePath();
  if (line) { c.strokeStyle = line; c.lineWidth = 4; c.lineJoin = 'round'; c.stroke(); }
  c.fillStyle = fill; c.fill(); c.restore();
}
export function pill(c, text, x, y) {
  font(c, 14); c.textAlign = 'center';
  const wide = c.measureText(text).width + 16;
  c.fillStyle = '#12302b'; c.beginPath(); c.roundRect(x - wide / 2, y - 23, wide, 22, 11); c.fill();
  c.fillStyle = '#fff'; c.fillText(text, x, y - 7);
}
