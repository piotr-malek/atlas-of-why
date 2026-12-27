const fresh = new URL(import.meta.url).search;
const S = await import(`./story.js${fresh}`);
const { font } = await import(`../../engine/shell.js${fresh}`);
const { AMBER, ANIMAL, ANIMAL_DARK, INK, ORANGE, muddy } = await import(`../../engine/style.js${fresh}`);
const { clamp } = S;
export const CLICK = '#ffffff', ECHO = AMBER;

/** The river sits between two bands kept free for labels, so no label can cover the dolphin or the fish. */
export const bands = (w) => (w < 480 ? { top: 74, low: 92 } : { top: 86, low: 88 });
export const tall = (w) => Math.round(bands(w).top + bands(w).low + ((S.LOW - S.TOP) * w) / S.WIDE);
export const dims = (w, h) => { const px = w / S.WIDE; return { px, small: w < 480, x: (m) => m * px, y: (m) => bands(w).top + (m - S.TOP) * px, low: h - bands(w).low }; };

function water(c, w, h) {
  muddy(c, w, h);
  for (let i = 0; i < w * h / 1500; i++) { c.fillStyle = i % 2 ? 'rgb(214 196 140 / .22)' : 'rgb(60 52 28 / .2)'; c.beginPath(); c.arc(((i * 0.61803) % 1) * w, ((i * 0.75488) % 1) * h, 0.8 + (i % 4) * 0.4, 0, 7); c.fill(); }
}
/** One sound: a curved front at radius r from its start, inside an angle to both sides of its direction. */
function front(c, [x, y], r, toward, spread, color, thick, alpha) {
  if (r <= 0 || alpha <= 0) return;
  c.save(); c.lineCap = 'round'; c.strokeStyle = color;
  for (const [back, a, t] of [[0, 1, 1], [thick * 1.9, 0.45, 0.7], [thick * 3.6, 0.2, 0.5]]) { if (r - back <= 0) continue; c.globalAlpha = alpha * a; c.lineWidth = thick * t; c.beginPath(); c.arc(x, y, r - back, toward - spread, toward + spread); c.stroke(); }
  c.restore();
}
// metres, nose at 0,0, pointing right, seen from above
const HALF = [[0, 0.02], [-0.03, 0.04, -0.12, 0.045, -0.2, 0.06], [-0.25, 0.14, -0.35, 0.18, -0.5, 0.2], [-0.75, 0.235, -1.05, 0.235, -1.3, 0.19], [-1.6, 0.14, -1.85, 0.07, -2.05, 0.035]];
const side = (sign) => HALF.slice(1).map((p) => 'C' + p.map((v, i) => (i % 2 ? v * sign : v)).join(' ')).join(' ');
const back = 'C-1.85 -.07 -1.6 -.14 -1.3 -.19 C-1.05 -.235 -.75 -.235 -.5 -.2 C-.35 -.18 -.25 -.14 -.2 -.06 C-.12 -.045 -.03 -.04 0 -.02 Z';
const BODY = new Path2D(`M0 .02 ${side(1)} L-2.05 -.035 ${back}`);
const FLIPPERS = new Path2D('M-.62 .2 C-.7 .36 -.86 .5 -1.02 .54 C-1.02 .42 -.98 .3 -.88 .2 Z M-.62 -.2 C-.7 -.36 -.86 -.5 -1.02 -.54 C-1.02 -.42 -.98 -.3 -.88 -.2 Z');
const FLUKES = new Path2D('M-1.98 0 C-2.06 .12 -2.2 .27 -2.38 .33 C-2.36 .2 -2.32 .08 -2.27 0 C-2.32 -.08 -2.36 -.2 -2.38 -.33 C-2.2 -.27 -2.06 -.12 -1.98 0 Z');
const FIN = new Path2D('M-1.02 0 C-1.12 .035 -1.24 .03 -1.36 0 C-1.24 -.03 -1.12 -.035 -1.02 0 Z');
function dolphin(c, place, px, angle) {
  c.save(); c.translate(...place); c.rotate(angle); c.scale(px, px);
  for (const p of [FLIPPERS, FLUKES]) { c.fillStyle = ANIMAL_DARK; c.fill(p); }
  c.fillStyle = ANIMAL; c.fill(BODY); c.fillStyle = ANIMAL_DARK; c.fill(FIN);
  c.fillStyle = INK; c.beginPath(); c.ellipse(-0.58, 0, 0.014, 0.03, 0, 0, 7); c.fill();
  for (const e of [-1, 1]) { c.beginPath(); c.ellipse(-0.31, 0.137 * e, 0.024, 0.012, -0.45 * e, 0, 7); c.fill(); }
  c.restore();
}
const BACK = new Path2D('M.5 0 C.4 -.13 .1 -.15 -.1 -.1 C-.22 -.06 -.32 -.025 -.4 -.015 L-.54 -.05 L-.5 0 L-.54 .05 L-.4 .015 C-.32 .025 -.22 .06 -.1 .1 C.1 .15 .4 .13 .5 0 Z');
/** known: false draws only a broken outline, for a fish the dolphin has not found. */
function fish(c, place, px, angle, known) {
  const size = px * 0.48;
  c.save(); c.translate(...place); c.rotate(angle); c.scale(size, size); c.lineWidth = 1.6 / size;
  if (known) { c.fillStyle = ORANGE; c.fill(BACK); } else { c.strokeStyle = '#fff'; c.setLineDash([4 / size, 3 / size]); c.stroke(BACK); }
  if (known) { c.fillStyle = INK; for (const e of [-0.075, 0.075]) { c.beginPath(); c.arc(0.34, e, 0.028, 0, 7); c.fill(); } }
  c.restore();
}
const heading = (a, b) => Math.atan2(b[1] - a[1], b[0] - a[0]);

export function draw(c, w, h, s) {
  const { small, px, x, y } = dims(w, h), m = S.moment(s), at = (p) => [x(p[0]), y(p[1])], thick = small ? 2.6 : 4;
  water(c, w, h);
  const first = m.heard && (!m.now.leave || s < (S.clicks[m.heard.i + 1]?.at ?? Infinity)) && m.now === m.heard ? m.heard : null;
  // what the echo told it: how far and which way
  if (first && first.i < 3 && s < first.leave) {
    const a = at(m.nose), b = at(m.fish), away = 0.2 * px, k = heading(a, b);
    c.save(); c.globalAlpha = clamp((s - first.back) / 0.3); c.strokeStyle = ECHO; c.lineWidth = small ? 2 : 3; c.setLineDash([small ? 6 : 9, small ? 5 : 7]);
    c.beginPath(); c.moveTo(a[0] + 6 * Math.cos(k), a[1] + 6 * Math.sin(k)); c.lineTo(b[0] - away * Math.cos(k), b[1] - away * Math.sin(k)); c.stroke(); c.restore();
  }
  fish(c, at(m.fish), px, m.tilt, m.known);
  for (const k of S.clicks) {
    const out = (s - k.at) * S.SLOW, gone = (s - k.hit) * S.SLOW, late = k.back + 0.12;
    if (out > 0 && gone < 0.9) front(c, at(k.from), out * px, k.angle, S.SPREAD, CLICK, thick, gone > 0 ? 0.6 * (1 - gone / 0.9) : 1);
    if (gone > 0 && s < late) front(c, at(k.fish), gone * px, heading(k.fish, k.from), 0.36, ECHO, thick, clamp((late - s) / 0.12));
  }
  dolphin(c, at(m.nose), px, m.angle);
  // the ears: the one that hears first is lit, large; both when the echo comes from straight ahead
  if (!m.eaten) S.EARS.forEach((e, i) => {
    const [ex, ey] = at(S.spot(m.nose, m.angle, e)), on = first && s < (first.leave ?? Infinity), late = on ? first.ears[i] - Math.min(...first.ears) : 0, main = on && late < 0.005;
    c.fillStyle = main ? ECHO : INK; c.strokeStyle = on ? ECHO : '#fff'; c.lineWidth = small ? 1.3 : 2; c.beginPath(); c.arc(ex, ey, (small ? 3.6 : 5.5) * (main ? 1.35 : 1), 0, 7); c.fill(); c.stroke();
  });
}
