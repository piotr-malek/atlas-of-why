// One hunt seen from above. Every click tells two things: how far (the wait) and which side (the ear that hears it first). Metres and seconds of the play; y grows downwards, so the dolphin's left is up.
export const SOUND = 1500; // metres a second in water
export const SLOW = 2.5, SWIM = 1.8, SPREAD = 0.62; // metres a second on the screen; SPREAD: how wide the click is drawn, to each side
export const WIDE = 6.4, TOP = -1.2, LOW = 1; // the part of the river in the picture, metres
export const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
export const ease = (v) => { const t = clamp(v); return t * t * (3 - 2 * t); };
export const far = (a, b) => Math.hypot(a[0] - b[0], a[1] - b[1]);
const mix = (a, b, k) => a.map((v, i) => v + (b[i] - v) * k);
/** A spot on the dolphin, given from its nose. */
export const spot = (p, angle, [x, y]) => [p[0] + x * Math.cos(angle) - y * Math.sin(angle), p[1] + x * Math.sin(angle) + y * Math.cos(angle)];
export const FOREHEAD = [-0.24, 0], EARS = [[-0.42, -0.14], [-0.42, 0.14]], MIDDLE = 0.9; // it turns around a point this far behind its nose
export const FISH = [[5.1, -0.95], [5.95, -0.25]];

const START = [1.7, 0.4], aim = (from, to) => Math.atan2(to[1] - from[1], to[0] - from[0]);
const nose = (middle, angle) => spot(middle, angle, [MIDDLE, 0]);
// where the dolphin is at each click: fish 0 or 1, gap from nose to fish (on: it swims this far straight on, to where it heard the fish, while the fish darts off), pause after the echo
const PLAN = [{ fish: 0, gap: null, rest: 1.9 }, { fish: 0, gap: 1.5, rest: 1.3 }, { fish: 1, on: 0.8, rest: 1.4 }, { fish: 1, gap: 0.7, rest: 0.05 }, { fish: 1, gap: 0.35, rest: 0.05 }, { fish: 1, gap: 0.12, rest: 0.05 }];
export const DART = 2, TURN = 0.5, FIRST = 1.6;
export const clicks = (() => {
  const list = []; let middle = START, angle = 0, t = FIRST;
  PLAN.forEach(({ fish: f, gap, on, rest }, i) => {
    const fish = FISH[f], last = list[i - 1];
    if (i) {
      last.leave = t; // from here it turns, then swims
      if (on) { last.turned = t; t += on / SWIM; middle = spot(middle, angle, [on, 0]); }
      else { const to = aim(middle, fish), turn = Math.abs(to - angle) > 0.01 ? TURN : 0, stop = mix(fish, middle, (gap + MIDDLE) / far(fish, middle)); last.turned = t + turn; t += turn + far(middle, stop) / SWIM; middle = stop; angle = to; }
    }
    const at = nose(middle, angle), from = spot(at, angle, FOREHEAD), hit = t + far(from, fish) / SLOW, ears = EARS.map((e) => hit + far(fish, spot(at, angle, e)) / SLOW);
    list.push({ i, middle, angle, nose: at, fish, from, at: t, hit, ears, back: Math.max(...ears) });
    t = Math.max(...ears) + rest;
  });
  return list;
})();
const LAST = clicks.at(-1);
export const BITE = LAST.back + 0.12 / SWIM, GONE = BITE + 1, SECONDS = GONE + 1.2;

export function moment(s) {
  const now = clicks.findLast((k) => s >= k.at) ?? clicks[0], next = clicks[now.i + 1];
  let { middle, angle, fish } = now, tilt = now.i < DART ? 0.45 : 0.75;
  if (next && s > now.leave) {
    if (next.i === DART) { const k = ease((s - now.leave) / (next.at - now.leave)); fish = mix(FISH[0], FISH[1], k); tilt = 0.45 + 0.3 * k; }
    if (now.turned > now.leave) angle += (next.angle - angle) * ease((s - now.leave) / TURN); else angle = next.angle; middle = mix(middle, next.middle, clamp((s - now.turned) / (next.at - now.turned)));
  }
  if (!next && s > now.back) middle = spot(middle, angle, [Math.min(0.12, (s - now.back) * SWIM), 0]);
  const at = nose(middle, angle), eaten = ease((s - BITE - 0.35) / 0.65);
  if (s > BITE) { fish = spot(at, angle, [-0.62 * eaten, 0]); }
  const heard = clicks.findLast((k) => s >= k.back);
  return { nose: at, angle, fish, tilt: s > LAST.back ? tilt + (angle - tilt) * ease((s - LAST.back) / 0.3) : tilt, now, heard, known: s >= clicks[0].back, eaten };
}
