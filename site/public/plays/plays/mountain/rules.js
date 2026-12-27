// Steady moist air crossing a ridge. Lifting as in Roe and Baker 2006; cloud delays and background rain as in Smith and Barstad 2004.
const G = 9.81, CP = 1004, LV = 2.5e6, RD = 287, EPS = 0.622;
export const DEFAULTS = {
  wind: 10, // m/s
  surfaceC: 26,
  tau: 1000, // s for cloud to turn into drops; Oregon stream isotopes suggest 800-1500 (Smith et al. 2005)
  fallSpeed: 4, // m/s, Roe and Baker 2006
  stability: 0.005, // 1/s, moist air, Smith and Barstad 2004
  wave: 1,
  backgroundMmDay: 10,
  lid: 12000, // m, lifting fades to nothing here
  layers: 24,
};
const P0 = 100500;

export function qsat(T, p) {
  const c = T - 273.15;
  const es = 611.2 * Math.exp((17.67 * c) / (c + 243.5)); // Bolton 1980
  return (EPS * es) / (p - (1 - EPS) * es);
}

// Temperature from moist static energy, total water and height; condenses whatever the air cannot hold.
export function settle(energy, total, z, p) {
  const dry = (energy - G * z - LV * total) / CP;
  if (total <= qsat(dry, p)) return { T: dry, vapour: total, cloud: 0 };
  let T = Math.max(dry, 300);
  for (let i = 0; i < 20; i++) {
    const q = qsat(T, p);
    const slope = CP + (LV * LV * q) / (461.5 * T * T);
    const step = (energy - G * z - CP * T - LV * q) / slope;
    T += Math.max(-25, Math.min(25, step));
    if (Math.abs(step) < 1e-4) break;
  }
  const vapour = Math.min(total, qsat(T, p));
  return { T, vapour, cloud: total - vapour };
}

function ambient(o) {
  const T0 = o.surfaceC + 273.15;
  const energy = CP * T0 + LV * qsat(T0, P0);
  const dz = o.lid / o.layers;
  const out = [], pressure = [P0];
  let p = P0, T = T0, z = 0;
  const step = 50;
  for (let k = 0; k < o.layers; k++) {
    const mid = (k + 0.5) * dz;
    while (z < mid) {
      p *= Math.exp((-G * step) / (RD * T));
      z += step;
      pressure.push(p);
      T = settle(energy, 1, z, p).T;
    }
    out.push({ z0: mid, mass: (p / (RD * T)) * dz, energy, vapour: qsat(T, p) });
  }
  while (z < o.lid) {
    p *= Math.exp((-G * step) / (RD * T));
    z += step;
    pressure.push(p);
    T = settle(energy, 1, z, p).T;
  }
  const at = (h) => {
    const i = Math.min(pressure.length - 2, Math.floor(h / step));
    return pressure[i] * (pressure[i + 1] / pressure[i]) ** (h / step - i);
  };
  const column = out.reduce((s, l) => s + l.mass * l.vapour, 0);
  return { layers: out, column, at };
}

export const lifted = (z0, h, lid) => h + z0 * (1 - h / lid);

// Hilbert transform: gives the upwind lean of air flowing over a ridge (hydrostatic mountain wave, Queney 1948).
export function lean(h) {
  const n = h.length, edge = 2 * n;
  const at = (j) => h[Math.max(0, Math.min(n - 1, j))];
  return Array.from({ length: n }, (_, i) => {
    let s = 0;
    for (let d = 1; d < edge; d += 2) s += (at(i + d) - at(i - d)) / d;
    return (2 / Math.PI) * s;
  });
}

/** heights in m at even spacing dx (m); the wind blows from index 0. */
export function cross(heights, dx, options = {}) {
  const o = { ...DEFAULTS, ...options };
  const { layers, column, at } = ambient(o);
  const n = heights.length;
  const m = o.stability / o.wind;
  const tilt = lean(heights);
  const swing = Math.max(1, ...tilt.map(Math.abs), ...heights);
  const calm = o.wave * Math.min(1, 0.7 / (m * swing)); // beyond this the wave would break
  const heightOf = (z0, i) => {
    const h = heights[i];
    const wave = Math.sin(m * z0) * tilt[i] + (Math.cos(m * z0) - 1) * h;
    return Math.max(h + z0 * 0.15 * (1 - h / o.lid), lifted(z0, h, o.lid) + calm * wave * (1 - z0 / o.lid));
  };
  const source = o.backgroundMmDay / 86400 / column; // per second, as a share of each layer's vapour
  const rain = new Float64Array(n);
  const paths = [];
  let left = 0, added = 0, enter = 0, vapourIn = 0;
  for (const l of layers) {
    const flux = l.mass * o.wind; // kg of air per second per metre of ridge
    const s = source * l.vapour;
    const still = dx / (o.wind / (1 - heights[0] / o.lid));
    const settling = (z, h) => Math.max(120, (z - h) / o.fallSpeed);
    const first = 1 - Math.exp(-still / o.tau), last = 1 - Math.exp(-still / settling(heightOf(l.z0, 0), heights[0]));
    let total = 0, energy = l.energy;
    { // enter in balance with the background rain
      const z = heightOf(l.z0, 0);
      total = settle(energy, 1, z, at(z)).vapour + (s * still) / first;
    }
    let drops = (s * still * (1 - last)) / last;
    enter += (total + drops) * flux;
    const path = { z: [], T: [], rh: [], cloud: [], drops: [], speed: [] };
    for (let i = 0; i < n; i++) {
      const h = heights[i];
      const z = heightOf(l.z0, i);
      const speed = o.wind / (1 - h / o.lid); // squeezed air speeds up
      const dt = dx / speed;
      const H = at(z);
      let air = settle(energy, total, z, H);
      const dry = air.cloud === 0;
      total += s * dt;
      added += s * dt * flux;
      if (dry) energy += LV * s * dt;
      const share = 1 - Math.exp(-dt / o.tau);
      const formed = air.cloud * share;
      total -= formed;
      drops += formed;
      if (dry) {
        const room = Math.max(0, qsat(air.T, H) - total);
        const back = Math.min(drops * share, room);
        drops -= back;
        total += back;
      }
      const fell = drops * (1 - Math.exp(-dt / settling(z, h)));
      drops -= fell;
      rain[i] += (fell * flux * 86400) / dx;
      air = settle(energy, total, z, H);
      path.z.push(z);
      path.T.push(air.T - 273.15);
      path.rh.push(Math.min(1, air.vapour / qsat(air.T, H)));
      path.cloud.push(air.cloud);
      path.drops.push(drops);
      path.speed.push(speed);
    }
    vapourIn += l.vapour * flux;
    left += (total + drops) * flux;
    paths.push(path);
  }
  const fallen = rain.reduce((a, r) => a + (r * dx) / 86400, 0);
  const flat = (o.backgroundMmDay / 86400) * n * dx;
  return { rain, paths, inflow: enter, left, added, fallen, wrung: Math.max(0, (fallen - flat) / vapourIn), options: o };
}

// Moist non-dimensional mountain height: above about 1 the real wind starts to go round or stall.
export const blocking = (heights, wind, stability = 0.005) => (stability * Math.max(...heights)) / wind;
