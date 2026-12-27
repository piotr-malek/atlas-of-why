// Weather shared by the plays that cut the land open.
const { rgb } = await import(`./stage.js${new URL(import.meta.url).search}`);
/** Clouds along the top of the picture; strength 0 to 1. */
export function clouds(c, w, y, size, strength) {
  if (strength <= 0) return;
  for (let i = 0, n = Math.ceil(w / (size * 0.8)) + 1; i < n; i++) {
    const x = (i / (n - 1)) * w, r = size * (0.8 + 0.45 * ((i * 0.618) % 1)), top = y + size * 0.25 * Math.sin(i * 2.4), g = c.createRadialGradient(x, top, r * 0.1, x, top, r);
    g.addColorStop(0, rgb([104, 124, 140], 0.75 * strength)); g.addColorStop(1, rgb([104, 124, 140], 0)); c.fillStyle = g; c.beginPath(); c.arc(x, top, r, 0, 7); c.fill();
  }
}
/** Rain from the clouds down to floor(x). s moves the drops, so they stop when the play does. */
export function rain(c, w, from, floor, s, strength, small) {
  if (strength <= 0) return;
  const gap = small ? 13 : 20;
  c.save(); c.globalAlpha = strength; c.strokeStyle = '#1d6fa5'; c.lineWidth = small ? 1.7 : 2; c.lineCap = 'round'; c.beginPath();
  for (let x = gap / 2, k = 0; x < w; x += gap, k++) for (let j = 0; j < 4; j++) {
    const rx = x + ((((k * 37 + j * 61) % 89) / 89) - 0.5) * gap, fall = floor(rx) - from, t = (s * (170 / fall) + ((k * 53 + j * 31) % 97) / 97) % 1, top = from + t * fall;
    c.moveTo(rx, top); c.lineTo(rx, Math.min(from + fall, top + 9));
  }
  c.stroke(); c.restore();
}
