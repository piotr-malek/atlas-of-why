const fresh = new URL(import.meta.url).search;
const S = await import(`./story.js${fresh}`);
const { WATER, mix, rgb } = await import(`../../engine/shell.js${fresh}`);
const { DRY, EARTH, GRASS, INK, LAND, LUSH, WITHERED } = await import(`../../engine/style.js${fresh}`);
const { clamp, ease } = S, hex = (v) => [1, 3, 5].map((i) => parseInt(v.slice(i, i + 2), 16)), DEAD = hex(WITHERED), PLANT = mix(LUSH, [255, 255, 255], 0.06), GREEN = mix(GRASS, [255, 255, 255], 0.3), TOP = 30;

/** Where the villages stand: side by side, or one below the other on a phone. */
export function plan(w) {
  const small = w < 620, gap = small ? 10 : 24;
  if (w < 480) { const p = Math.round(w * 0.47); return { small, stacked: true, boxes: [0, 1, 2].map((n) => [gap + 2, TOP + n * (p + 34), p]), h: TOP + 3 * (p + 34) - 16 }; }
  const p = Math.min(250, (w - gap * 4) / 3), left = (w - p * 3 - gap * 2) / 2;
  return { small, boxes: [0, 1, 2].map((n) => [left + n * (p + gap), TOP, p]), band: TOP + p + 12, h: Math.round(TOP + p + 84) };
}

/** One rice plant: three blades from one spot. size: height; droop: 0 upright, 1 fallen over. */
function plant(c, x, y, size, droop) {
  c.beginPath();
  for (const side of [-1, 0, 1]) { c.moveTo(x, y); c.quadraticCurveTo(x + side * size * 0.15, y - size * (0.7 - 0.4 * droop), x + (side || 0.25 * droop) * size * (0.42 + 0.35 * droop), y - size * (1 - 0.85 * droop) * (side ? 0.8 : 1)); }
  c.stroke();
}
export function insect(c, x, y, size, angle) {
  c.save(); c.translate(x, y); c.rotate(angle); c.scale(size, size); c.strokeStyle = c.fillStyle = INK; c.lineWidth = 0.13; c.lineCap = 'round'; c.beginPath();
  for (const q of [-0.32, 0, 0.32]) for (const e of [-1, 1]) { c.moveTo(q * 0.8, 0.2 * e); c.lineTo(q * 1.5, 0.62 * e); }
  for (const e of [-1, 1]) { c.moveTo(0.6, 0.1 * e); c.lineTo(1, 0.36 * e); }
  c.stroke(); c.beginPath(); c.ellipse(-0.08, 0, 0.56, 0.3, 0, 0, 7); c.fill(); c.beginPath(); c.arc(0.56, 0, 0.2, 0, 7); c.fill(); c.restore();
}

/** One field. f: bare 0 to 1, grown 0 to 1, withered 0 to 1, runs: water on it 0 to 1. over: how far the ground goes on to the right and down. */
export function patch(c, x, y, side, f, over = 0) {
  const dead = f.withered ?? 0, bare = f.bare ?? 0;
  c.lineCap = 'round';
  c.fillStyle = rgb(dead ? mix(DRY, DEAD, dead * 0.55) : mix(DRY, GREEN, 1 - bare)); c.fillRect(x, y, side + over, side + over);
  if (f.runs) { c.fillStyle = rgb(WATER, 0.45 * f.runs); c.fillRect(x, y, side + over, side + over); }
  c.lineWidth = Math.max(1.1, side * 0.0364);
  for (let r = 0; r < 3; r++) for (let q = 0; q < 3; q++) {
    const px = x + side * (0.2 + 0.3 * q), py = y + side * (0.33 + 0.29 * r);
    if (bare > 0.5) { c.strokeStyle = rgb(DEAD); c.beginPath(); c.moveTo(px, py); c.lineTo(px, py - side * 0.05); c.stroke(); } else { c.strokeStyle = rgb(mix(PLANT, hex('#7a5a2c'), dead)); plant(c, px, py, side * (0.1 + 0.16 * f.grown), dead); }
  }
}
/** One village: canal along the top, a ditch down beside each row of fields, the fields, the insects. t: steps into its season. */
export function village(c, v, [left, top, p], t, seen) {
  const n = S.SIDE, ditch = p * 0.035, cell = p / n, side = cell - ditch, look = v.date.map((_, i) => S.field(v, i, t));
  const corner = (i) => [left + (i % n) * cell + ditch, top + Math.floor(i / n) * cell + ditch / 2];
  c.save(); c.globalAlpha = seen; c.lineCap = 'round';
  c.fillStyle = EARTH; c.fillRect(left - 2, top - 2, p + 4, p + 4);
  c.fillStyle = rgb(WATER); c.fillRect(left - 2, top - p * 0.075, p + 4, p * 0.065);
  // a ditch carries water down to the last field in its row that gets some
  for (let x = 0; x < n; x++) { let reach = 0; for (let y = 0; y < n; y++) if (look[y * n + x].runs > 0.01) reach = Math.max(reach, (y + 0.9) * look[y * n + x].runs); if (reach) c.fillRect(left + x * cell, top - p * 0.02, ditch, reach * cell + p * 0.02); }
  look.forEach((f, i) => patch(c, ...corner(i), side, f));
  const spots = [[0.3, 0.33], [0.68, 0.7], [0.72, 0.28]], place = (q, step) => v.pests.filter((o) => o.born <= step && o.at.length > step && o.at[step] === q.at[step]).indexOf(q);
  for (const q of v.pests) {
    const now = S.pest(q, t); if (!now || now.seen <= 0) continue;
    const k = Math.min(S.STEPS - 1, Math.floor(clamp(t, 0, S.STEPS))), one = Math.max(q.born, Math.min(k, q.at.length - 1)), two = Math.max(q.born, Math.min(k + 1, q.at.length - 1));
    const spot = (i, step) => { const [x, y] = corner(i), s = spots[Math.max(0, place(q, step)) % 3]; return [x + s[0] * side, y + s[1] * side]; }, a = spot(now.from, one), b = spot(now.to, two), far = Math.hypot(b[0] - a[0], b[1] - a[1]);
    c.globalAlpha = seen * now.seen;
    insect(c, a[0] + (b[0] - a[0]) * now.k, a[1] + (b[1] - a[1]) * now.k - (now.from === now.to ? 0 : Math.sin(Math.PI * now.k) * cell * 0.2), side * 0.23, far > side * 0.5 && now.k < 1 && now.k > 0 ? Math.atan2(b[1] - a[1], b[0] - a[0]) : -0.5);
  }
  c.restore();
}
const land = (c, w, h) => { c.fillStyle = LAND; c.fillRect(0, 0, w, h); };
export function draw(c, w, h, s) {
  land(c, w, h);
  plan(w).boxes.forEach((box, n) => { const on = n ? ease((s - S.ACTS[n]) / 0.6) : 1; if (on) village(c, S.VILLAGES[n], box, S.at(S.CLOCK[n], s), on); });
}
