// A village of 4 by 4 fields. Four steps make one season; in step k the fields with date k are cut, then watered and planted again.
export const SIDE = 4, FIELDS = SIDE * SIDE, STEPS = 4, START = 6;
export const PLANS = ['apart', 'groups', 'together'];
export const BREED = 1.27, STAY = 0.34; // insects multiply this much a step; this share survives on bare land. Chosen so that planting apart leaves three times as many as planting together, as counted on Bohol.
export const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
export const ease = (v) => { const t = clamp(v); return t * t * (3 - 2 * t); };
const DATE = { apart: (x, y) => (x + 2 * y) % 4, groups: (x) => (x < SIDE / 2 ? 0 : 2), together: () => 0 };
export const FIRST = [0, 3, 5, 10, 8, 15]; // the fields where the insects start
export const beside = (i) => { const x = i % SIDE, y = Math.floor(i / SIDE); return [[x + 1, y], [x, y + 1], [x - 1, y], [x, y - 1]].filter(([a, b]) => a >= 0 && b >= 0 && a < SIDE && b < SIDE).map(([a, b]) => b * SIDE + a); };

/** One season. water: how many fields can be watered in one step; the ones farthest from the canal go without. */
export function season(plan, water, first = FIRST) {
  const date = Array.from({ length: FIELDS }, (_, i) => DATE[plan](i % SIDE, Math.floor(i / SIDE))), dry = new Array(FIELDS).fill(false), pests = [];
  for (let k = 0; k < STEPS; k++) date.map((d, i) => (d === k ? i : -1)).filter((i) => i >= 0).slice(water).forEach((i) => (dry[i] = true));
  const add = (at, born) => pests.push({ born, died: Infinity, at: [...new Array(born).fill(at), at] }), here = (k, i) => pests.filter((p) => p.died === Infinity && p.at[k] === i).length;
  first.forEach((i) => add(i, 0));
  let owed = 0.5;
  for (let k = 0; k < STEPS; k++) {
    const stuck = [];
    for (const p of pests) {
      if (p.died < Infinity) continue;
      const i = p.at[k], green = beside(i).filter((j) => date[j] !== k && !(dry[j] && date[j] < k)).sort((a, b) => here(k + 1, a) - here(k + 1, b)); // it can only reach the fields right beside its own
      if (date[i] !== k) p.at.push(i);
      else if (green.length) p.at.push(green[0]);
      else stuck.push(p);
    }
    // on bare land a third survive, in the fields that get water again first
    stuck.sort((a, b) => a.at[k] - b.at[k]).forEach((p, n) => (n < Math.round(stuck.length * STAY) ? p.at.push(p.at[k]) : (p.died = k)));
    if (k === STEPS - 1) break;
    const alive = pests.filter((p) => p.died === Infinity).sort((a, b) => here(k + 1, a.at[k + 1]) - here(k + 1, b.at[k + 1]));
    owed += alive.length * (BREED - 1);
    for (let n = 0; owed >= 1; owed--, n++) add(alive[n % alive.length].at[k + 1], k + 1);
  }
  return { plan, water, date, dry, pests, left: pests.filter((p) => p.died === Infinity).length, dried: dry.filter(Boolean).length };
}
/** What a field looks like t steps into the season: bare 0 to 1, grown 0 to 1, withered 0 to 1, and how much water runs to it. */
export function field(v, i, t) {
  const a = t - v.date[i], runs = ease((a - 0.45) / 0.3) * (1 - ease((a - 1.2) / 0.4));
  if (a < 0) return { grown: (a + STEPS) / STEPS, runs: 0 };
  if (a < 0.45) return { bare: ease(a / 0.18), grown: 1, runs: 0 };
  if (v.dry[i]) return { bare: 1 - ease((a - 0.6) / 0.3), grown: 0.3, withered: ease((a - 0.6) / 0.5), runs: 0 };
  return { bare: 1 - ease((a - 0.6) / 0.4), grown: Math.max(0.2, a / STEPS), runs };
}
/** Where insect p is: on its way from one field to another, how far (k), and how visible. */
export function pest(p, t) {
  const k = Math.min(STEPS - 1, Math.floor(clamp(t, 0, STEPS))), f = t - k;
  if (p.born && t < p.born) return null;
  if (p.died < Infinity) return t > p.died + 0.45 ? null : { from: p.at.at(-1), to: p.at.at(-1), k: 0, seen: 1 - ease((t - p.died - 0.24) / 0.2) };
  return { from: p.at[Math.min(k, p.at.length - 1)], to: p.at[Math.min(k + 1, p.at.length - 1)], k: ease((f - 0.1) / 0.32), seen: p.born ? ease((t - p.born) / 0.3) : 1 };
}

export const ENOUGH = FIELDS / 2; // little water: enough for half the fields at a time. Two neighbours, water for one: Lansing et al. 2017
export const VILLAGES = ['apart', 'together', 'groups'].map((plan) => season(plan, ENOUGH));
export const SECONDS = 23, ACTS = [0, 8, 15.6]; // seconds
// when each village is at which step of its season: [second, step]. The middle one waits on bare land and again when the water runs out.
export const CLOCK = [[[3.4, 0], [7.8, 4]], [[9.2, 0], [11.4, 0.45], [13.6, 1.2], [15.2, 4]], [[17, 0], [21.6, 4]]];
export function at(clock, s) {
  if (s <= clock[0][0]) return -0.001;
  for (let i = 1; i < clock.length; i++) if (s < clock[i][0]) { const [[a, x], [b, y]] = [clock[i - 1], clock[i]]; return x + ((y - x) * (s - a)) / (b - a); }
  return STEPS;
}

/** The harvest of the published model (Lansing et al. 2017, PNAS): H = 5 - a / (0.1 + fp) - b fw, for 12 by 12 fields in groups of size by size. fp: share of fields within 2 with the same date; fw: share of all fields with it. */
export function harvest(size, a = 0.5, b = 9.6, n = 12) {
  let seed = 7; const chance = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
  const date = Array.from({ length: n * n }, (_, i) => (size === 1 ? Math.floor(chance() * 4) : size === n ? 0 : (Math.floor((i % n) / size) + 2 * Math.floor(i / n / size)) % 4)), share = [0, 1, 2, 3].map((d) => date.filter((v) => v === d).length / (n * n));
  return date.reduce((sum, d, i) => { const near = date.filter((_, j) => j !== i && Math.abs((j % n) - (i % n)) <= 2 && Math.abs(Math.floor(j / n) - Math.floor(i / n)) <= 2); return sum + 5 - a / (0.1 + near.filter((v) => v === d).length / near.length) - b * share[d]; }, 0) / (n * n);
}
