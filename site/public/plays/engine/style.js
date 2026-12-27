// The one palette for all animations and drawings. What each colour means: STYLE.md.
export const WATER = [22, 96, 150], WARM = [214, 120, 40], MUD = [152, 118, 70];
export const DRY = [214, 176, 112], GRASS = [122, 170, 92], LUSH = [22, 110, 72], UNSEEN = [104, 124, 116];
export const INK = '#16221f', GROUND = '#12302b', RAIN = '#7cc4e8', PALE = '#eaf2ef', AMBER = '#f2b84b', ORANGE = '#e0892b';
export const SILT = ['#dcbd80', '#c9a463'], EARTH = '#8a6a45', WITHERED = '#a88752', ANIMAL = '#4a616c', ANIMAL_DARK = '#384b54';
const fade = (c, h, from, to) => { const g = c.createLinearGradient(0, 0, 0, h); g.addColorStop(0, from); g.addColorStop(1, to); return g; };
export const LAND = '#c9dbb8';  // land seen from above, around the thing shown
export const sky = (c, w, h) => { c.fillStyle = fade(c, h, '#b9d3d9', '#eaf3f1'); c.fillRect(0, 0, w, h); };
export const muddy = (c, w, h) => { c.fillStyle = fade(c, h, '#a0967a', '#776d52'); c.fillRect(0, 0, w, h); };
