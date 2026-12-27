const fresh = new URL(import.meta.url).search; // same ?v= for every file, so a cached old one is never mixed in
const { calm, el, mix, rgb, stage } = await import(`../../engine/stage.js${fresh}`);
const { DRY, GRASS, GROUND, INK, LUSH, ORANGE, PALE, RAIN, UNSEEN, WARM: DRYAIR, WATER: WET, sky } = await import(`../../engine/style.js${fresh}`);
const { blocking, cross } = await import(`./rules.js${fresh}`);

const N = 160, DX = 1500, MAX = 3000, VILLAGE = 112, FLAT = 10, SKY = 5400, PAD = 20;
const PLACES = {
  'sri-lanka': { tab: 'Sri Lanka', name: 'Sri Lanka', side: 'Sri Lanka', start: 'from the sea', wet: 'Wet side', dry: 'Dry zone', ends: ['South-west coast', 'East coast'], peak: [0.45, 'Central Highlands'] },
  sohra: { tab: 'Sohra', name: 'the hills of Sohra, India', side: 'the Khasi Hills', start: 'over the Bangladesh plain', wet: 'Sohra side', dry: 'Far side', ends: ['Bangladesh plain', 'Brahmaputra valley'], peak: [0.5, 'Khasi Hills'] },
  mustang: { tab: 'Himalaya', name: 'the Himalaya in Nepal', side: 'the Himalaya', start: 'from the south', wet: 'Wet side', dry: 'Upper Mustang', ends: ['Lowland plain', ''], peak: [0.6, 'Annapurna range'] },
};
const smooth = (a, r) => a.map((_, i) => { const s = a.slice(Math.max(0, i - r), i + r + 1); return s.reduce((x, y) => x + y, 0) / s.length; });
const mm = (v) => (v < 1 ? 'under 1' : v < 20 ? Math.round(v).toString() : (Math.round(v / 10) * 10).toLocaleString('en-GB'));
const clamp = (v, a = 0, b = 1) => Math.max(a, Math.min(b, v));
const at = (row, f) => { const i = clamp(f, 0, row.length - 1.001), j = Math.floor(i); return row[j] + (row[j + 1] - row[j]) * (i - j); };

/** host's place attribute picks the region that opens first: the one in the story the reader came from. */
export async function mount(root, host) {
  const data = await (await fetch(new URL(`./places.json${fresh}`, import.meta.url))).json();
  const land = new Float64Array(N);
  const from = { 'sri-lanka-tanks': 'sri-lanka', namashung: 'mustang' }[host?.getAttribute('place')] ?? host?.getAttribute('place'), home = PLACES[from] ? from : 'sri-lanka';
  const order = [home, ...Object.keys(PLACES).filter((k) => k !== home)];
  let mode = home, turned = false, step = -1, scene, cursor = 80, time = 0;
  let trip = 0, playing = !calm.matches; // trip: how far the air has come, 0 to 1

  const title = el('h3');
  const caption = el('p', { className: 'task' });
  const result = el('p', { className: 'result' });
  const said = el('p', { className: 'said', role: 'status' });
  const canvas = el('canvas', { tabIndex: 0 });
  const play = el('button', { className: 'main', onclick: () => { if (trip >= 1) trip = 0; playing = !playing; tell(); run.ask(); } });
  const slide = el('input', { type: 'range', min: 0, max: 1000, step: 5, 'aria-label': 'Move the air along the wind', oninput: () => { playing = false; trip = slide.value / 1000; tell(); run.ask(); } });
  const turn = el('button', { textContent: 'Turn the wind round', onclick: () => { turned = !turned; update(); go(); } });
  const flat = el('button', { textContent: 'Flatten', onclick: () => { land.fill(0); turned = false; update(); rest(); } });
  const custom = el('div', { className: 'tools' }, turn, flat);
  const tabs = el('div', { className: 'tabs', role: 'group', 'aria-label': 'Choose the land' });
  for (const id of [...order, 'custom']) tabs.append(el('button', { textContent: PLACES[id]?.tab ?? 'Custom', id, onclick: () => { mode = id; update(); PLACES[id] || Math.max(...land) > 150 ? go() : rest(); } }));
  root.className = 'play';
  root.append(el('div', { className: 'head' }, el('p', { className: 'kicker', textContent: 'Watch and try' }), title), caption, tabs,
    el('div', { className: 'stage' }, canvas), el('div', { className: 'trip' }, play, slide), custom, result, said, about());

  const go = () => { trip = calm.matches ? 1 : 0; playing = !calm.matches; tell(); run.ask(); };
  const rest = () => { trip = 1; playing = false; tell(); run.ask(); };

  // ---------- model ----------
  function update() {
    const place = data[mode], back = turned && !place;
    const heights = place ? smooth(place.height_m, 1) : Array.from(land);
    const dx = place ? (place.km * 1000) / (heights.length - 1) : DX;
    const course = place ? smooth(place.height_m, 2) : back ? [...heights].reverse() : heights;
    const sim = cross(place ? [...Array(PAD).fill(heights[0]), ...course] : course, dx, { backgroundMmDay: FLAT });
    const row = (key, r) => smooth(place ? sim.paths[0][key].slice(PAD) : sim.paths[0][key], r);
    const model = place ? null : back ? [...sim.rain].reverse() : [...sim.rain];
    const rain = place ? smooth(place.rain_mm, 1) : model, n = heights.length;
    const top = Math.max(...course), high = smooth(course, 3), crest = Math.max(...high);
    const climb = high.findIndex((h) => h > crest * 0.25) / (n - 1), over = high.findLastIndex((h) => h > crest * 0.8) / (n - 1);
    const wet = rain.indexOf(Math.max(...rain));
    let dry = wet;
    for (let i = wet; i >= 0 && i < n; i += back ? -1 : 1) if (rain[i] < rain[dry]) dry = i;
    scene = { place, heights, dx, back, n, rain, top, wet, dry, climb, over, flat: top < 150, max: Math.max(place ? 0 : 60, ...rain), z: row('z', 4) };
    for (const b of tabs.children) b.setAttribute('aria-pressed', String(b.id === mode));
    canvas.classList.toggle('live', !place);
    custom.style.display = place ? 'none' : '';
    title.textContent = place ? `Follow the wind across ${PLACES[mode].name}` : 'Build a mountain, keep a village dry';
    step = -1;
    tell();
  }
  const wind = (w, h) => { const { base, px } = shape(w, h), small = w < 480; return (q) => Math.max(band(w) + (small ? 66 : 78), base - at(scene.z, q * (scene.n - 1)) * px - (small ? 34 : 44)); };
  // the arrow keeps one speed on the screen, uphill and downhill
  const where = (t) => {
    const w = canvas.clientWidth || 700, h = canvas.clientHeight || 430;
    if (scene.track?.w !== w || scene.track.h !== h) {
      const way = wind(w, h), far = [0];
      for (let k = 1; k <= 240; k++) far.push(far[k - 1] + Math.hypot((0.93 * w) / 240, way(0.035 + (0.93 * k) / 240) - way(0.035 + (0.93 * (k - 1)) / 240)));
      scene.track = { w, h, far };
    }
    const { far } = scene.track, goal = t * far[240], k = clamp(far.findIndex((d) => d >= goal), 1, 240);
    return 0.035 + (0.93 * (k - 1 + (goal - far[k - 1]) / (far[k] - far[k - 1]))) / 240;
  };

  // what happens on the way, written into the sky where it happens
  const starts = () => { const a = clamp(scene.climb, Math.min(0.15, scene.over * 0.6), 0.9); return [0, a, Math.max(a + 0.04, scene.over)]; };
  const steps = () => {
    const s = scene, times = s.rain[s.wet] / Math.max(1, s.rain[s.dry]);
    if (s.flat) return [['Wet wind blows in', 'The same rain falls everywhere']];
    return [['Wet wind blows in', PLACES[mode]?.start ?? 'and brings some rain'], ['Air rises and cools', 'Its water falls as rain'], ['Air sinks and warms', times > 10 ? 'Hardly any rain falls' : times > 3 ? 'Much less rain falls' : 'Less rain falls']];
  };

  let speak;
  function tell() {
    const s = scene, p = PLACES[mode], tens = (v) => Math.max(10, Math.round(v / 10) * 10), times = tens(s.rain[s.wet]) / tens(s.rain[s.dry]), village = s.rain[VILLAGE];
    slide.value = Math.round(trip * 1000);
    play.textContent = playing ? 'Pause' : trip >= 1 ? 'Play again' : 'Play';
    const q = where(trip), now = trip >= 1 ? 3 : q < starts()[1] ? 0 : q < starts()[2] ? 1 : 2;
    if (now === step) return;
    step = now;
    caption.innerHTML = p
      ? `Why does one side of ${p.side} get up to <b>${Math.round(times)} times</b> as much rain as the other?`
      : s.flat ? '<b>Drag the land up</b> in front of the village to keep the rain away.'
      : now < 3 ? 'Watch where the rain falls now.'
      : turned ? (village > FLAT ? '<b>Same mountain, same village, other wind.</b> Now the village is on the wet side.' : '<b>The wind now comes from the other side.</b> The village still gets little rain.')
      : village < FLAT / 2 ? '<b>The mountain keeps the village dry.</b> Now turn the wind round.'
      : '<b>The village still gets rain.</b> Try a higher mountain between the wind and the village.';
    result.innerHTML = p
      ? `From June to September, <b>${mm(s.rain[s.wet])} mm</b> of rain falls at the wettest spot and <b>${mm(s.rain[s.dry])} mm</b> at the driest spot behind the mountains. The wet spot gets about <b>${Math.round(times)} times</b> as much.`
      : `The village gets <b>${mm(village)} mm</b> of rain a day. Without a mountain it gets ${FLAT} mm.` + (blocking(s.heights, 10) > 1 ? ' <span class="warn">A real wind would start to go round a mountain this high. That is left out here.</span>' : '');
    result.style.visibility = now === 3 && !s.flat ? '' : 'hidden';
    turn.classList.toggle('main', !p && now === 3 && !turned && !s.flat && village < FLAT / 2);
    canvas.setAttribute('role', p ? 'img' : 'application');
    canvas.setAttribute('aria-label', p ? `${p.name}: air crosses the mountains from left to right. ${result.textContent}` : `Land you can shape. Left and right arrows choose a spot, up and down arrows change its height. Highest point ${Math.round(s.top)} metres.`);
    clearTimeout(speak);
    speak = setTimeout(() => (said.textContent = now === 3 ? `${caption.textContent} ${result.textContent}` : `${now ? '' : caption.textContent} ${steps()[now]?.join(' ') ?? ''}.`), 500);
  }

  // ---------- drawing ----------
  const band = (w) => (w < 480 ? 84 : 62); // sky kept free for the labels
  const shape = (w, h) => { const base = Math.round(band(w) + (h - band(w)) * 0.67); return { base, px: (base - band(w)) / (mode === 'mustang' ? 9600 : scene.place ? 3700 : SKY) }; };
  const X = (x, w) => (scene.back ? 1 - x : x) * w;
  const font = (c, size, bold = true) => (c.font = `${bold ? 600 : 400} ${size}px Inter, system-ui, sans-serif`);

  function draw(c, w, h, dt) {
    time += dt;
    if (playing && dt) { trip = Math.min(1, trip + dt / 17); if (trip >= 1) playing = false; tell(); }
    const s = scene, { base, px } = shape(w, h), n = s.n, y = (m) => base - m * px, small = w < 480;
    const u = where(trip), f = u * (n - 1), gx = X(u, w), done = trip >= 1;
    const reached = (i) => done || (s.back ? 1 - i / (n - 1) : i / (n - 1)) <= u;
    sky(c, w, base);

    const way = wind(w, h), head = done ? 0.97 : u;
    weather(c, w, way, head, y, small);

    // the one thing that moves: the wind
    const turnAt = clamp(s.over, 0.1, 0.95);
    c.lineCap = 'round'; c.lineWidth = 5;
    for (let q = 0; q < head; q += 0.01) {
      const e = Math.min(head, q + 0.011);
      c.strokeStyle = rgb(s.flat ? WET : mix(WET, DRYAIR, (q - turnAt + 0.04) / 0.16));
      c.beginPath(); c.moveTo(X(q, w), way(q)); c.lineTo(X(e, w), way(e)); c.stroke();
    }
    { const ax = X(head, w), ay = way(head), a = Math.atan2(ay - way(head - 0.02), ax - X(head - 0.02, w));
      c.save(); c.translate(ax, ay); c.rotate(a); c.fillStyle = c.strokeStyle; c.beginPath(); c.moveTo(13, 0); c.lineTo(-6, -10); c.lineTo(-6, 10); c.closePath(); c.fill(); c.restore(); }

    // land takes its colour, and the bars rise, once the air has passed
    c.beginPath(); s.heights.forEach((m, i) => c.lineTo((i / (n - 1)) * w, y(m)));
    c.lineTo(w, h); c.lineTo(0, h); c.closePath(); c.fillStyle = GROUND; c.fill();
    c.lineWidth = 8;
    for (let i = 1; i < n; i++) {
      const wet = s.place ? Math.log(Math.max(s.rain[i], 60) / 150) / Math.log(12) : Math.log(Math.max(s.rain[i], 0.5) / 1.5) / Math.log(12);
      c.strokeStyle = rgb(!reached(i) ? UNSEEN : wet < 0.5 ? mix(DRY, GRASS, wet * 2) : mix(GRASS, LUSH, wet * 2 - 1));
      c.beginPath(); c.moveTo(((i - 1) / (n - 1)) * w, y(s.heights[i - 1]) + 3); c.lineTo((i / (n - 1)) * w + 0.6, y(s.heights[i]) + 3); c.stroke();
    }
    const floor = h - 12, room = floor - base - 56, tall = (i) => (s.rain[i] / s.max) * room;
    c.fillStyle = RAIN;
    for (let i = 0; i < n; i++) if (reached(i)) c.fillRect((i / n) * w, floor - tall(i), Math.max(1, w / n - 0.7), tall(i));
    c.fillStyle = 'rgb(234 242 239 / .4)'; c.fillRect(0, floor, w, 1);
    c.fillStyle = PALE; c.textAlign = 'left'; c.textBaseline = 'alphabetic'; font(c, 13);
    c.fillText(s.place ? 'Rain on the ground, June to September' : 'Rain on the ground in one day', 10, base + 26);

    // names of places
    c.fillStyle = INK; font(c, 12);
    if (s.place) {
      const p = PLACES[mode], i = Math.round(p.peak[0] * (n - 1));
      c.fillStyle = PALE; c.textAlign = 'center';
      const px0 = clamp((i / (n - 1)) * w, 60, w - 60), py = y(Math.min(...s.heights.slice(Math.max(0, i - 8), i + 9))) + 28;
      c.strokeStyle = GROUND; c.lineWidth = 6; c.lineJoin = 'round'; c.strokeText(p.peak[1], px0, py); c.fillText(p.peak[1], px0, py);
      if (!done) { c.fillStyle = INK; c.textAlign = 'left'; if (u > 0.3 && !small) tag(c, p.ends[0], 8, base - 14, w); c.textAlign = 'right'; if (u < 0.7 && p.ends[1]) tag(c, p.ends[1], w - 8, y(s.heights[n - 1]) - 14, w); }
    } else {
      const vx = (VILLAGE / (n - 1)) * w, vy = y(s.heights[VILLAGE]);
      house(c, vx, vy); c.textAlign = 'center'; font(c, 12); c.fillStyle = PALE; c.fillText('Village', vx, vy + 20);
      if (root.getRootNode().host && canvas.matches(':focus-visible')) { c.strokeStyle = ORANGE; c.lineWidth = 2; c.beginPath(); c.arc((cursor / (n - 1)) * w, y(land[cursor]), 11, 0, 7); c.stroke(); }
      else if (!playing) { const j = s.flat ? 80 : s.heights.indexOf(Math.max(...s.heights)); hand(c, (j / (n - 1)) * w, y(s.heights[j]) + (s.flat && !calm.matches ? Math.sin(time * 3) * 7 - 4 : 0)); }
      if (s.flat && !playing) run.ask();
    }

    if (done) ends(c, w, h, floor, tall);
    labels(c, w, way, head, small);
  }

  // the two numbers that matter, at the end
  function ends(c, w, h, floor, tall) {
    const s = scene, p = PLACES[mode], size = w < 480 ? 13 : 15;
    const spots = s.place ? [[s.wet, p.wet], [s.dry, p.dry]] : [[VILLAGE, 'Village']];
    for (const [i, name] of spots) {
      font(c, size); c.textAlign = 'center'; c.fillStyle = '#ffe2a8';
      const text = `${name} ${mm(s.rain[i])} mm`, half = c.measureText(text).width / 2 + 8;
      const x = clamp(((i + 0.5) / s.n) * w, half, w - half), from = Math.max(0, Math.floor(((x - half) / w) * s.n)), to = Math.min(s.n, Math.ceil(((x + half) / w) * s.n));
      let clear = tall(i);
      if (i !== s.wet) for (let j = from; j < to; j++) clear = Math.max(clear, tall(j));
      c.fillText(text, x, floor - clear - 8);
    }
  }

  function labels(c, w, way, head, small) {
    const s = scene, texts = steps(), from = starts(), size = small ? 12.5 : 14.5, line = Math.round(size * 1.28), pad = small ? 6 : 10, gap = small ? 5 : 10;
    const layout = (most, give) => {
    const boxes = texts.map((parts, k) => {
      const rows = [];
      parts.forEach((part, j) => {
        font(c, size, j === 0);
        let row = '';
        for (const word of part.split(' ')) { const next = row ? `${row} ${word}` : word; if (row && c.measureText(next).width > most - pad * 2) { rows.push([row, j === 0]); row = word; } else row = next; }
        rows.push([row, j === 0]);
      });
      const wide = Math.max(...rows.map(([t, bold]) => { font(c, size, bold); return c.measureText(t).width; })) + pad * 2;
      return { k, rows, wide, tall: rows.length * line + pad * 1.4, x: X(((k === 1 ? s.climb : from[k]) + (from[k + 1] ?? 1)) / 2, w) };
    });
    const inside = (b) => (b.x = clamp(b.x, gap + b.wide / 2, w - gap - b.wide / 2));
    boxes.forEach(inside);
    if (boxes.length > 1) { // the climb keeps its place, its neighbours stand beside it
      const mid = boxes[1], [left, right] = s.back ? [boxes[2], boxes[0]] : [boxes[0], boxes[2]];
      const lack = left.wide + gap * 2 - (mid.x - mid.wide / 2), over = right.wide + gap * 2 - (w - mid.x - mid.wide / 2);
      if (lack > 0 && lack < give && over + lack <= 0) mid.x += lack;
      else if (over > 0 && over < give && lack + over <= 0) mid.x -= over;
      left.x = Math.min(left.x, mid.x - mid.wide / 2 - gap - left.wide / 2);
      right.x = Math.max(right.x, mid.x + mid.wide / 2 + gap + right.wide / 2);
      left.out = left.x - left.wide / 2 < gap - 1; right.out = right.x + right.wide / 2 > w - gap + 1;
    }
    return boxes;
    };
    // no room for all three: narrower labels first, then the climb gives way a little more
    const room = Math.min(200, (w - gap * 4) / 3);
    let boxes;
    for (const [narrow, give] of [[1, 0.08], [0.88, 0.08], [0.88, 0.14], [0.76, 0.14], [0.76, 0.22]]) { boxes = layout(room * narrow, give * w); if (!boxes.some((b) => b.out)) break; }
    canvas.layout = { h: canvas.clientHeight, boxes: [], missing: [], keep: [['arrow', [X(head, w) - 10, way(head) - 8, 20, 16]]] }; // read by tools/check_labels.py
    for (const b of boxes) {
      const seen = clamp((head - from[b.k] - (b.k ? 0 : 0.035)) / 0.025);
      if (seen && b.out) canvas.layout.missing.push(b.rows[0][0]);
      if (!seen || b.out) continue;
      let low = Infinity; // just above the clouds, or the arrow where the sky is clear
      for (let x = Math.max(0, b.x - b.wide / 2); x <= Math.min(w, b.x + b.wide / 2); x += 6) {
        const wet = rainAt((x / w) * (s.n - 1)), big = small ? 0.72 : 1;
        low = Math.min(low, way(s.back ? 1 - x / w : x / w) - (wet ? (29 + 1.6 * (9 + 21 * Math.sqrt(wet))) * big : 20));
      }
      const top = Math.max(8, low - b.tall - 4), left = b.x - b.wide / 2;
      canvas.layout.boxes.push([b.rows[0][0], [left, top, b.wide, b.tall], seen]);
      c.globalAlpha = seen;
      c.fillStyle = 'rgb(255 255 255 / .94)'; c.beginPath(); c.roundRect(left, top, b.wide, b.tall, 8); c.fill();
      c.fillStyle = INK; c.textAlign = 'center';
      b.rows.forEach(([t, bold], j) => { font(c, size, bold); c.fillText(t, b.x, top + pad * 0.7 + line * (j + 0.78)); });
      c.globalAlpha = 1;
    }
  }

  // how hard it rains at a spot, 0 to 1. Little rain is left to the bars, and the page says so.
  const rainAt = (i) => { const s = scene, v = at(s.rain, i); return s.place ? (v < s.max / 5 ? 0 : v / s.max) : v < FLAT * 0.9 ? 0 : 0.12 + (0.88 * v) / s.max; };

  // clouds and rain appear once the wind has passed, and stay
  function weather(c, w, way, head, y, small) {
    const s = scene, gap = small ? 13 : 20, big = small ? 0.72 : 1, puffs = [];
    c.strokeStyle = '#1d6fa5'; c.lineWidth = small ? 1.7 : 2; c.lineCap = 'round'; c.beginPath();
    for (let x = gap / 2, k = 0; x < w; x += gap, k++) {
      const q = s.back ? 1 - x / w : x / w, i = (x / w) * (s.n - 1), wet = rainAt(i);
      if (!wet || q > head) continue;
      const grown = Math.min(1, (head - q) / 0.05), roof = way(q) - 12 * big, ground = y(at(s.heights, i));
      const drops = 1 + Math.round(wet * 7), fall = Math.max(10, ground - roof);
      if (grown > 0.6) for (let j = 0; j < drops; j++) {
        const t = (time * (60 / fall + 0.6) + ((k * 53 + j * 31) % 97) / 97) % 1, rx = x + ((((k * 37 + j * 61) % 89) / 89) - 0.5) * gap;
        const top = roof + t * fall; c.moveTo(rx, top); c.lineTo(rx, Math.min(ground, top + 8));
      }
      puffs.push([x, roof - 6 * big, (9 + 21 * Math.sqrt(wet)) * big * grown, wet, k]);
    }
    c.stroke();
    for (const [x, py, size, wet, k] of puffs) {
      if (size < 1) continue;
      const tone = mix([250, 252, 252], [112, 134, 150], wet * 1.05), cx = x + (((k * 41) % 11) - 5) * big, cy = py - size * 0.3 - ((k * 29) % 11) * big, R = size * (1.35 + ((k * 17) % 5) / 12);
      const g = c.createRadialGradient(cx, cy, 0, cx, cy, R);
      g.addColorStop(0, rgb(tone, 0.95)); g.addColorStop(0.45, rgb(tone, 0.8)); g.addColorStop(1, rgb(tone, 0));
      c.fillStyle = g; c.beginPath(); c.arc(cx, cy, R, 0, 7); c.fill();
    }
  }
  function tag(c, text, x, y, w) {
    const t = c.measureText(text).width, a = c.textAlign, half = t / 2 + 6;
    if (a === 'center') x = Math.max(half + 3, Math.min(w - half - 3, x));
    const left = a === 'center' ? x - half : a === 'right' ? x - t - 6 : x - 6;
    c.fillStyle = 'rgb(255 255 255 / .88)'; c.beginPath(); c.roundRect(left, y - 12, t + 12, 18, 5); c.fill(); c.fillStyle = INK; c.fillText(text, x, y + 1.5);
  }
  function house(c, x, y) { c.fillStyle = '#b23a0a'; c.beginPath(); c.moveTo(x - 11, y - 11); c.lineTo(x, y - 21); c.lineTo(x + 11, y - 11); c.fill(); c.fillStyle = '#fff1c9'; c.fillRect(x - 8, y - 11, 16, 11); c.fillStyle = INK; c.fillRect(x - 2.5, y - 7, 5, 7); }
  function hand(c, x, y) { c.fillStyle = ORANGE; c.strokeStyle = '#fff'; c.lineWidth = 2; c.beginPath(); c.arc(x, y, 13, 0, 7); c.fill(); c.stroke(); c.beginPath(); c.moveTo(x - 4, y - 2); c.lineTo(x, y - 7); c.lineTo(x + 4, y - 2); c.moveTo(x - 4, y + 2); c.lineTo(x, y + 7); c.lineTo(x + 4, y + 2); c.stroke(); }

  // ---------- input ----------
  function press(i, height) {
    const top = Math.max(0, Math.min(MAX, height));
    const change = top - land[i];
    for (let j = 0; j < N; j++) {
      const g = Math.exp(-(((j - i) / 9) ** 2));
      const edge = Math.min(1, j / 12, (N - 1 - j) / 12);
      land[j] = Math.max(0, Math.min(MAX, land[j] + change * g * edge));
    }
  }
  const drag = (e) => {
    const b = canvas.getBoundingClientRect(), { base, px } = shape(b.width, b.height);
    press(Math.round(((e.clientX - b.left) / b.width) * (N - 1)), (base - (e.clientY - b.top)) / px);
    update(); rest();
  };
  canvas.onpointerdown = (e) => { if (scene.place) return; canvas.setPointerCapture(e.pointerId); drag(e); };
  canvas.onpointermove = (e) => { if (!scene.place && canvas.hasPointerCapture(e.pointerId)) drag(e); };
  canvas.onkeydown = (e) => {
    if (scene.place || !e.key.startsWith('Arrow')) return;
    e.preventDefault();
    if (e.key === 'ArrowLeft') cursor = Math.max(12, cursor - 4);
    if (e.key === 'ArrowRight') cursor = Math.min(N - 13, cursor + 4);
    if (e.key === 'ArrowUp') press(cursor, land[cursor] + 200);
    if (e.key === 'ArrowDown') press(cursor, land[cursor] - 200);
    update(); rest();
  };
  canvas.onpointerup = () => { if (!scene.place && !scene.flat) go(); };
  canvas.addEventListener('blur', () => run.ask());
  canvas.addEventListener('focus', () => run.ask());

  const run = stage(canvas, (w) => Math.round(Math.max(400, Math.min(500, w * 0.62)) + band(w)), draw);
  update();
  if (calm.matches) rest();
  return () => { run.stop(); clearTimeout(speak); };
}

function about() {
  const d = el('details');
  d.innerHTML = `<summary>How this works, and what it leaves out</summary>
<p>Your browser follows 24 layers of moist air over the land. As air rises it cools, and once it can hold no more water the rest turns to cloud, then rain. As it sinks it warms and dries. Every gram of water is accounted for.</p>
<p><b>The science:</b> air rising over a ridge and the delay before cloud becomes rain follow <a href="https://doi.org/10.1175/1520-0469(2004)061%3C1377:ALTOOP%3E2.0.CO;2">Smith and Barstad (2004)</a> and <a href="https://earthweb.ess.washington.edu/roe/GerardWeb/Publications_files/RoeBaker_PrecipPatt_JAS06.pdf">Roe and Baker (2006)</a>. We used typical published values and did not adjust them to fit our three places.</p>
<p><b>What is measured and what is calculated:</b> at the real places the land and the blue rain bars are measured. The path of the wind is calculated, and clouds are drawn where the measured rain falls. Rain and clouds are drawn only where at least a fifth of the wettest spot's rain falls (in Custom, at least as much as on flat land); the bars show all of it. In Custom everything is calculated.</p>
<p><b>How well it does:</b> we let the same calculation guess where the most rain falls, then checked it against the measured rain. Across Sohra and Sri Lanka the wettest spot lands within about 10 km of the real one. In the Himalaya it misses by more than 20 km. The likely reason: against mountains this high, real wind stalls or goes round.</p>
<p><b>What it leaves out</b></p><ul>
<li>The calculation is for steady, very wet monsoon wind. In Custom that makes the rain very heavy on one side and almost gone on the other.</li>
<li>Each place is shown for June to September only. Sri Lanka's dry side gets its rain in another season.</li>
<li>Real wind can stall in front of high mountains or go round them, <a href="https://centaur.reading.ac.uk/id/eprint/108384">as studied in India's Western Ghats</a>. Here it must go over.</li>
<li>Valleys that funnel clouds, and thunderstorms that grow by themselves.</li></ul>
<p><b>Data:</b> rain from CHIRPS v3 (satellites and rain gauges, average 1991 to 2020, about 5 km grid). Heights from Copernicus GLO-30 through Mapterhorn.</p>`;
  return d;
}
