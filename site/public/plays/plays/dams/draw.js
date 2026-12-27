const fresh = new URL(import.meta.url).search;
const S = await import(`./story.js${fresh}`);
const { WATER, font, mix, rgb } = await import(`../../engine/shell.js${fresh}`);
const { DRY, EARTH, GROUND, INK, PALE, RAIN, sky } = await import(`../../engine/style.js${fresh}`);
const { clouds, rain } = await import(`../../engine/scene.js${fresh}`);
const M = 300, { clamp } = S, UNDER = [18, 48, 43];

export const tall = (w) => (w < 620 ? 440 : 490);
export const dims = (w, h) => { const small = w < 620, px = small ? 20 : 27, base = h - (small ? 90 : 68) + S.ROCK * px; return { small, px, base, x: (u) => u * w, y: (z) => base - z * px, low: base - S.HILL * px - 12, rock: base - S.ROCK * px }; };

export function draw(c, w, h, s) {
  const { small, px, x, y, rock } = dims(w, h), m = S.moment(s), U = (i) => i / M;
  const fill = (top, from, to, bottom, color) => { const a = Math.round(from * M), b = Math.round(to * M); c.beginPath(); for (let i = a; i <= b; i++) c.lineTo(x(U(i)), y(top(U(i)))); for (let i = b; i >= a; i--) c.lineTo(x(U(i)), y(bottom(U(i)))); c.closePath(); c.fillStyle = color; c.fill(); };
  const dam = (i) => (u) => Math.max(S.ground(u), S.ground(u) + (S.dam(u, S.DAMS[i]) - S.ground(u)) * m.built[i]);
  const pool = (i) => S.ground(S.DAMS[i]) + m.pool, solid = (u) => Math.max(S.ground(u), ...S.DAMS.map((d, i) => (Math.abs(u - d) < 0.026 ? dam(i)(u) : -9)));
  const top = (u) => Math.max(solid(u), ...S.DAMS.map((d, i) => (m.pool > 0.02 && u < d && u > d - 0.13 ? pool(i) : -9)));
  sky(c, w, y(-1.5));
  clouds(c, w, small ? 16 : 24, small ? 44 : 66, m.rain);
  rain(c, w, small ? 24 : 34, (px_) => y(top(clamp(px_ / w))), s, clamp(m.rain * 1.4 - 0.4), small);

  // water on the land: the river, the pools behind the dams, and what rushes down the slope
  if (m.river > S.BED + 0.04) fill(() => m.river, S.RIVER - S.HALF, S.RIVER + S.HALF, () => S.BED - 0.3, rgb(WATER));
  if (m.pool > 0.02) S.DAMS.forEach((d, i) => fill((u) => Math.max(S.ground(u), Math.min(pool(i), S.ground(u) + 9)), d - 0.13, d, S.ground, rgb(WATER)));
  if (m.runs > 0.02) fill((u) => top(u) + m.thick * m.runs * (0.35 + 0.65 * (u / S.RIVER)), 0, S.RIVER - S.HALF + 0.012, top, rgb(mix(WATER, [255, 255, 255], 0.12)));

  // the ground, the water in it, the rock below
  fill(S.ground, 0, 1, () => S.ROCK, GROUND);
  c.fillStyle = rgb(DRY, 0.16); for (let i = 0; i < w / (small ? 3 : 4); i++) { const u = (i * 0.61803) % 1, z = S.ROCK + 0.15 + (S.ground(u) - S.ROCK - 0.45) * ((i * 0.75488) % 1); c.beginPath(); c.arc(x(u), y(z), 1 + (i % 3) * 0.5, 0, 7); c.fill(); }
  const wet = (u) => Math.min(S.table(u, m.L), S.ground(u));
  fill(wet, 0, 1, () => S.ROCK, rgb(mix(UNDER, WATER, 0.8), 0.86));
  c.strokeStyle = RAIN; c.lineWidth = small ? 1.6 : 2; c.beginPath(); for (let i = 0; i <= M; i++) { const u = U(i), z = wet(u); z < S.ground(u) - 0.02 ? c.lineTo(x(u), y(z)) : c.moveTo(x(u), y(z)); } c.stroke();
  c.fillStyle = INK; c.fillRect(0, rock, w, h - rock); font(c, small ? 11.5 : 13); c.fillStyle = PALE; c.textAlign = 'right'; c.fillText('Solid rock', w - 12, rock + (small ? 22 : 26));

  // the bare slope and the dams
  c.strokeStyle = rgb(DRY); c.lineWidth = small ? 4 : 6; c.lineJoin = 'round'; c.beginPath(); for (let i = 0; i <= M; i++) c.lineTo(x(U(i)), y(S.ground(U(i))) + (small ? 2 : 3)); c.stroke();
  S.DAMS.forEach((d, i) => m.built[i] && fill(dam(i), d - 0.026, d + 0.026, (u) => S.ground(u) - 0.05, EARTH));

  // drops: as many as the measured share of the rain, in hundredths. White on the slope runs off, light blue sinks in.
  const size = small ? 1.9 : 2.6;
  if (m.runs > 0.05) { c.strokeStyle = 'rgb(255 255 255 / .85)'; c.lineWidth = small ? 1.5 : 2; c.lineCap = 'round'; c.globalAlpha = m.runs; c.beginPath(); for (let i = 0; i < m.streaks; i++) { const u = ((i * 0.61803 + s * 0.42) % 1) * (S.RIVER - S.HALF - 0.02), v = u + 0.016, up = m.thick * m.runs * 0.5; c.moveTo(x(u), y(top(u) + up)); c.lineTo(x(v), y(top(v) + up)); } c.stroke(); c.globalAlpha = 1; }
  if (m.soak > 0.02) { c.fillStyle = RAIN; c.globalAlpha = m.soak; for (let i = 0; i < m.sinks; i++) { const u = m.when === 'after' ? S.DAMS[i % 4] - 0.02 - 0.085 * (((i >> 2) * 0.618 + (i % 4) * 0.21) % 1) : 0.04 + 0.66 * ((i * 0.618) % 1), from = S.ground(u) - 0.15, k = (s * 0.55 + (m.when === 'after' ? (i >> 2) / 4.5 + (i % 4) * 0.06 : i * 0.7549)) % 1; c.beginPath(); c.arc(x(u), y(from + (wet(u) - from) * k), size, 0, 7); c.fill(); } c.globalAlpha = 1; }
  if (m.seep && !m.rain) { c.fillStyle = RAIN; c.globalAlpha = m.seep; for (let i = 0; i < 12; i++) { const side = i % 4 ? -1 : 1, k = (s * 0.3 + i * 0.29) % 1, u = S.RIVER + side * (0.2 - 0.15 * k), z = S.BED + 0.1 + (m.L - S.BED - 0.1) * ((i * 0.618) % 1) * 0.9 - 0.7 * (1 - k); if (z < S.ground(u) - 0.05) { c.beginPath(); c.arc(x(u), y(z), size, 0, 7); c.fill(); c.strokeStyle = RAIN; c.lineWidth = size * 0.8; c.lineCap = 'round'; c.beginPath(); c.moveTo(x(u), y(z)); c.lineTo(x(u) + side * size * 4.5, y(z) + size * 1.6); c.stroke(); } } c.globalAlpha = 1; }
}
