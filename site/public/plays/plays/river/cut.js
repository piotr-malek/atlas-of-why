const fresh = new URL(import.meta.url).search;
const S = await import(`./story.js${fresh}`);
const { WATER, head, mix, rgb } = await import(`../../engine/shell.js${fresh}`);
const { EARTH, GROUND, INK, MUD, SILT, sky } = await import(`../../engine/style.js${fresh}`);
const M = 240, { clamp, ease } = S;

export const dims = (w, h) => { const small = w < 620, base = h - (small ? 158 : 150), px = small ? 17 : 25; return { small, base, px, y: (m) => base - m * px, low: base - S.CREST * px - 14 }; };

/** old: is there an old bed near the river? Everything is worked out for a break on the right; with an old bed it is mirrored to the left. */
export function cut(c, w, h, s, old) {
  const { small, base, px, y } = dims(w, h), m = S.moment(s), { laid, moved, eaten, out, dry, level, dug } = m, right = !old, depth = S.bed(old, dug), gone = clamp(out / 0.2), now = S.shelf(laid), mid = S.river(moved) + 0.025 * eaten;
  const X = (u) => (right ? u : 1 - u) * w, U = (i) => i / M, at = (u) => Math.round(u * M), deep = () => (base - h) / px;
  sky(c, w, base);
  const fill = (top, from, to, bottom, color) => { c.beginPath(); for (let i = from; i <= to; i++) c.lineTo(X(U(i)), y(top(U(i)))); for (let i = to; i >= from; i--) c.lineTo(X(U(i)), y(bottom(U(i)))); c.closePath(); c.fillStyle = color; c.fill(); };
  const a = at(S.LEFT), b = at(S.RIGHT), inside = (u) => u >= S.LEFT && u <= S.RIGHT + 0.03 * eaten, thalweg = S.floor(mid, laid, moved, eaten), end = S.RIGHT + 0.05;
  const ground = (u) => {
    const z = inside(u) ? S.floor(u, laid, moved, eaten) : S.outside(u, depth);
    return gone && u > mid && u < end ? z + (Math.min(z, thalweg * Math.max(0, 1 - (u - mid) / (end - mid))) - z) * gone : z;
  };
  const top = (u) => ground(u) + S.fresh(u, m.fresh.silt);
  const water = (mud) => rgb(mix(WATER, MUD, 0.75 * mud)), low = -0.25 - depth, pool = (z, color) => fill(() => z, at(S.OLD - S.OLD_HALF), at(S.OLD + S.OLD_HALF), () => -3, color);

  // water stands behind the ground, so the ground cuts it to shape
  const newLevel = -0.5 + 0.6 * m.fresh.silt + 1.1 * (m.fresh.on ? m.fresh.flood : 0);
  let front = 0, reach = 0;
  if (m.wide) {
    if (m.flood > 0.28) fill(() => level, 0, M, () => -3, water(m.mud)); else fill(() => level, at(S.MID - S.HALF), at(S.MID + S.HALF), () => -3, water(m.mud));
    if (old && m.flood > 0.02 && m.flood <= 0.28) pool(low + 2.6 * m.flood, water(m.mud));
  } else if (!gone) fill(() => level, a, at(S.RIGHT + 0.02), () => -3, water(eaten || moved ? 0 : m.mud));
  else {
    reach = clamp((out - 0.08) / 0.72); front = mid + ((old ? S.OLD : 1.03) - mid) * reach;
    const full = clamp((out - 0.76) / 0.24), flow = (u) => ground(u) + (0.45 + (level - ground(mid) - 0.45) * (1 - ease((u - mid) / 0.12))) * clamp((front - u) / 0.05 + 0.25) * (1 - dry);
    fill(() => level, a, at(mid), () => -3, water(0));
    if (dry < 1) fill((u) => level + (flow(u) - level) * gone, at(mid), at(Math.min(1, Math.max(front, mid + S.HALF * (1 - gone)))), () => -3, water(0));
    if (!m.fresh.on && (old ? full : dug)) pool(old ? -0.25 - S.FILLED + (S.FILLED - 0.25) * full : -0.5, water(0));
    if (m.fresh.on) fill(() => newLevel, at(S.RIGHT + 0.02), M, () => -3, water(m.fresh.done < 1 ? m.fresh.mud : 0));
  }
  fill(ground, 0, M, deep, GROUND);

  // silt between the banks: one band for each flood drawn; the river cuts through them where it moves, and fills the bed it leaves
  if (laid > 0) {
    c.save(); c.beginPath(); for (let i = a; i <= b + 8; i++) c.lineTo(X(U(i)), y(ground(U(i)))); c.lineTo(X(U(b + 8)), base); c.lineTo(X(U(a)), base); c.clip();
    const bands = Math.ceil(laid - 1e-6);
    if (moved) fill(ground, a, b, () => 0, SILT[(bands - 1) % 2]);
    for (let k = 0; k < bands; k++) fill((u) => S.floor(u, Math.min(laid, k + 1)), a, b, (u) => Math.max(-S.DEEP, S.floor(u, k)), SILT[k % 2]);
    c.restore();
  }
  if (gone) fill((u) => Math.max(0, ground(u)), b, at(end), () => 0, EARTH); // what is left of the bank

  // grains of silt sinking while a flood stands
  const grain = (n, grains, from, to, z0) => { c.fillStyle = '#f0d9a0'; for (let i = 0; i < n; i++) { const u = from + ((i * 0.618) % 1) * (to - from), start = ((i * 0.377) % 1) * 0.9, z = z0 - 0.1 - (z0 - top(u)) * clamp(start + grains * 1.1); if (z > top(u) + 0.05) { c.beginPath(); c.arc(X(u), y(z), small ? 1.3 : 1.8, 0, 7); c.fill(); } } };
  if (m.wide && m.flood > 0.6) grain(90, clamp((s - S.AT.flood) / 4), 0, 1, level);
  if (m.sinking) grain(80, m.sinking, S.LEFT + 0.045, S.RIGHT - 0.045, level);
  if (m.fresh.on && m.fresh.sinking) grain(40, m.fresh.sinking, end + 0.01, 1, newLevel);

  // the banks
  if (m.built) { fill((u) => S.wall(u, S.LEFT) * m.built, at(S.LEFT - S.FOOT), at(S.LEFT + S.FOOT), () => 0, EARTH); if (gone < 0.97) fill((u) => S.worn(u, eaten, gone) * m.built, at(S.RIGHT - S.FOOT), at(S.RIGHT + S.FOOT), () => 0, EARTH); }
  const strip = (from, to, color, thick, up) => { c.strokeStyle = color; c.lineWidth = thick; c.lineCap = 'butt'; c.beginPath(); for (let i = at(from); i <= at(to); i++) c.lineTo(X(U(i)), y(S.outside(U(i), depth)) + up); c.stroke(); };
  const green = (color, thick, up) => { strip(0, near, color, thick, up); if (dug > 0.05) { strip(far, S.OLD - S.OLD_HALF, color, thick, up); strip(S.OLD + S.OLD_HALF, 1, color, thick, up); } else strip(far, 1, color, thick, up); };
  const near = m.built ? S.LEFT - S.FOOT + 0.002 : S.MID - S.HALF, far = m.built ? S.RIGHT + (gone > 0.97 ? 0.05 : S.FOOT - 0.002) : S.MID + S.HALF;
  green('#5f9a56', 6, 3);
  if (m.thin) { c.globalAlpha = m.thin; green('#e6c98c', 4, 0); c.globalAlpha = 1; }
  if (m.fresh.silt) for (let k = 0; k < 2; k++) { const from = (S.NEW * k) / 2, to = Math.min(m.fresh.silt, (S.NEW * (k + 1)) / 2); if (to > from) fill((u) => ground(u) + S.fresh(u, to), at(S.RIGHT + 0.01), M, (u) => ground(u) + S.fresh(u, from), SILT[k]); }

  // how high the bed stands above the land
  const tall = clamp(s - S.AT.high);
  if (tall) {
    const x = X(S.LEFT + 0.07), up = y(now * ease(tall));
    c.lineWidth = 2; c.setLineDash([5, 4]); c.beginPath(); c.moveTo(X(S.LEFT + 0.03), base); c.lineTo(X(S.RIGHT + 0.09), base); c.strokeStyle = 'rgb(22 34 31 / .55)'; c.stroke(); c.setLineDash([]);
    c.strokeStyle = c.fillStyle = INK; c.beginPath(); c.moveTo(x, base); c.lineTo(x, up); c.stroke();
    if (tall > 0.4) for (const [q, d] of [[up, 1], [base, -1]]) { c.beginPath(); c.moveTo(x, q); c.lineTo(x - 5, q + 8 * d); c.lineTo(x + 5, q + 8 * d); c.closePath(); c.fill(); }
  }
  if (eaten > 0.02 && !gone) head(c, [X(S.RIGHT - 0.045 + 0.05 * eaten), y(level - 0.55)], right ? 0 : Math.PI, rgb(WATER), '#fff'); // the river working on the bank
  if (reach > 0.12 && !dry) { const q = (u) => [X(u), y(ground(u) + 0.3)], lead = Math.min(front - 0.01, old ? S.OLD - 0.028 : 0.965), tip = q(lead), before = q(lead - 0.02); head(c, tip, Math.atan2(tip[1] - before[1], tip[0] - before[0]), rgb(WATER), '#fff'); }
}
