// A river between its banks, anywhere: what stands where at each moment of the play. Heights are drawn, not to scale, 0 is the land outside.
// u runs across the picture, 0 to 1. Everything is worked out for a break on the right; the drawing mirrors it for the left.
export const HIGH = 4, CREST = 6, DEEP = 1.4, FLOOD = 1.25, LOW = -0.35, NEW = 0.7; // NEW: silt on the new side at the end
export const FILLED = 0.8, DUG = 1.5; // depth of an old bed, partly filled with silt, and of the bed the river ends in
export const MID = 0.5, LEFT = 0.27, RIGHT = 0.73, HALF = 0.07, OLD = 0.89, OLD_HALF = 0.06, FOOT = 0.04, FLOODS = 7;
export const SECONDS = 47;
export const AT = { flood: 2, banks: 6, silt: 8.5, high: 21.5, eat: 24.5, out: 28.5, dry: 33.5, fresh: 39, end: 45 }; // seconds
export const share = (s) => s / SECONDS;

export const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
export const ease = (v) => { const t = clamp(v); return t * t * (3 - 2 * t); };
const swell = (f) => ease(f / 0.32) - ease((f - 0.68) / 0.32); // a flood: up, stays, down
const cycle = (s, from, to, floods) => { const k = clamp((s - from) / ((to - from) / floods), 0, floods), n = Math.min(floods - 1, Math.floor(k)), f = k - n; return { flood: swell(f), mud: f < 0.32 ? f / 0.32 : 1 - clamp((f - 0.32) / 0.36), sinking: f > 0.32 && f < 0.68 ? (f - 0.32) / 0.36 : 0, done: (n + clamp((f - 0.32) / 0.36)) / floods }; };

/** laid: how many floods have dropped their silt between the banks. */
export const shelf = (laid) => (HIGH * clamp(laid, 0, FLOODS)) / FLOODS;
export const river = (moved) => MID + 0.155 * moved;

export function moment(s) {
  const wide = s < AT.silt, first = cycle(s, AT.silt, AT.high, FLOODS), second = cycle(s, AT.fresh, AT.end, 2), swollen = swell((s - AT.flood) / (AT.banks - AT.flood));
  const built = ease((s - AT.banks) / (AT.silt - AT.banks - 0.4)), work = clamp((s - AT.eat) / (AT.out - AT.eat)), out = clamp((s - AT.out) / (AT.dry - AT.out)), dry = ease((s - AT.dry) / 2.5);
  const moved = ease(work / 0.7), eaten = ease((work - 0.6) / 0.4), laid = wide ? 0 : FLOODS * first.done;
  return {
    wide, built, moved, eaten, out, dry, laid, flood: wide ? swollen : first.flood, mud: wide ? swollen : first.mud, sinking: wide ? 0 : first.sinking,
    fresh: { ...second, silt: NEW * second.done, on: s > AT.fresh }, dug: ease((s - AT.dry) / 3.5), thin: clamp((s - AT.flood - 1.6) / 1) * (1 - 0.75 * built),
    level: shelf(laid) + LOW + FLOOD * (wide ? swollen : first.flood) + 0.25 * eaten * (1 - out) - 0.75 * clamp(out / 0.6) - 1.2 * dry,
  };
}
const dip = (u, mid, left, right = left) => { const q = (u - mid) / (u > mid ? right : left); return Math.abs(q) < 1 ? (1 - q * q) ** 0.8 : 0; };
/** How deep the bed outside the banks is: none, or an old one half filled, until the river digs its own. */
export const bed = (old, dug) => { const from = old ? FILLED : 0; return from + (DUG - from) * dug; };
/** The land outside the banks: it falls away a little on both sides. depth: of the bed on the side that breaks. */
export const outside = (u, depth = 0) => -0.25 * ease((Math.max(u, 1 - u) - 0.76) / 0.06) - depth * dip(u, OLD, OLD_HALF);
/** Silt the river drops on its new side: thickest right beside the water. */
export const fresh = (u, silt) => (u > RIGHT ? silt * clamp((u - RIGHT) / 0.05) * (0.3 + 0.7 * Math.exp(-Math.max(0, Math.abs(u - OLD) - OLD_HALF) / 0.025)) : 0);
export const floor = (u, laid, moved = 0, eaten = 0) => shelf(laid) - DEEP * dip(u, river(moved) + 0.025 * eaten, HALF, HALF + 0.06 * eaten);
export const wall = (u, mid) => clamp((FOOT - Math.abs(u - mid)) / 0.026) * CREST;
/** The bank that breaks: its river side is worn away, then it is gone. */
export const worn = (u, eaten, gone = 0) => (eaten && u < RIGHT - FOOT + 0.055 * eaten ? 0 : wall(u, RIGHT)) * (1 - gone);
