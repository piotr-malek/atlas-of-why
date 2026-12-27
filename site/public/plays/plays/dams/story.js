// A slope, the ground under it and a river at its foot, cut open. Heights are drawn, not to scale; 0 is the land beside the river. u runs across the picture, 0 to 1.
// Shares of a year's rain in the Agula valley, Ethiopia, before (2004-06) and after (2014-16) the works: Gebremicael et al. 2020, table 6.
export const YEAR = { before: { rain: 540, sinks: 43, flood: 262, dry: 22, all: 284 }, after: { rain: 642, sinks: 116, flood: 47, dry: 37, all: 84 } };
export const NEXT = { before: { dry: 36 }, after: { dry: 27 } }; // Genfel, the valley next door with few works
export const share = (when, what) => YEAR[when][what] / YEAR[when].rain;
export const AT = { rain1: 1.8, dry1: 4.8, build: 7.4, rain2: 9.8, dry2: 12.8, rain3: 14.6, dry3: 17.6, end: 22 }, SECONDS = AT.end; // seconds
export const HILL = 5, BED = -1.7, ROCK = -4.4, RIVER = 0.8, HALF = 0.095, DAMS = [0.18, 0.33, 0.48, 0.63], CREST = 0.95, FULL = 0.78, FLOOD = 1.5;
export const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
export const ease = (v) => { const t = clamp(v); return t * t * (3 - 2 * t); };
const FOOT = RIVER - HALF;

export const ground = (u) => {
  if (u <= FOOT) return 0.1 + (HILL - 0.1) * (1 - u / FOOT) ** 1.05;
  const q = (u - RIVER) / HALF;
  if (Math.abs(q) < 1) return (q < 0 ? 0.1 * -q : 0) + BED * (1 - q * q) ** 0.8;
  return 1.1 * ease((u - RIVER - HALF) / 0.16);
};
export const dam = (u, d) => { const q = Math.abs(u - d); return q < 0.026 ? ground(d) + CREST * clamp((0.026 - q) / 0.017) : -Infinity; };

const SEASONS = [[AT.rain1, AT.dry1, 'before'], [AT.rain2, AT.dry2, 'after'], [AT.rain3, AT.dry3, 'after']];
const swell = (s, from, to, up, down) => ease((s - from) / up) - ease((s - to) / down);
const now = (s) => SEASONS.findLast(([from]) => s >= from) ?? SEASONS[0];

// The store in the ground is a simple bucket: what sinks in raises it, a slow loss lowers it (as much a year as the bare slope puts in), and what stands above the river bed drains to the river.
const FILL = 13, LOSS = (FILL * share('before', 'sinks')) / (AT.rain2 - AT.rain1), DRAIN = 0.05, STEP = 0.02, START = -3.5;
const sinking = (s) => { const [from, to, when] = now(s); return share(when, 'sinks') * swell(s, from + 0.4, to + 0.4, 1, 1) / (to - from); };
const store = [START];
for (let i = 1; i <= SECONDS / STEP + 1; i++) { const s = i * STEP, L = store[i - 1]; store.push(L + STEP * (FILL * sinking(s) - LOSS - DRAIN * Math.max(0, L - BED))); }
export const level = (s) => store[Math.round(clamp(s, 0, SECONDS) / STEP)];
/** The top of the water in the ground: level with the river beside it, higher under the hill. */
export const table = (u, L) => { const away = u < RIVER ? (RIVER - u) / RIVER : (u - RIVER) / (1 - RIVER) * 0.25; return Math.min(L + 0.32 * (L - ROCK) * ease(away * 1.1), u < FOOT || u > RIVER + HALF ? ground(u) - 0.3 : Infinity); };

export function moment(s) {
  const [from, to, when] = now(s), L = level(s), rain = swell(s, from, to, 0.5, 0.5), runs = swell(s, from + 0.3, to, 0.6, 0.8), flood = swell(s, from + 0.6, to + 0.2, 0.9, 1.2);
  const depth = FLOOD * (share(when, 'flood') / share('before', 'flood')) ** 0.6; // a wide river's depth grows with its flow to the power 3/5 (Manning)
  return {
    L, rain, when, runs, thick: 0.5 * (share(when, 'flood') / share('before', 'flood')) ** 0.6, streaks: Math.round(share(when, 'flood') * 100), sinks: Math.round(share(when, 'sinks') * 100),
    river: Math.max(L, BED + depth * flood), flood, built: DAMS.map((_, i) => ease((s - AT.build - 0.4 * i) / 0.8)),
    pool: when === 'after' ? FULL * swell(s, from + 0.3, to, 1.2, 1.8) : 0, soak: swell(s, from + 0.5, to + 0.2, 0.6, 1.4), seep: L > BED + 0.05 ? clamp((L - BED) / 0.3) : 0,
  };
}
