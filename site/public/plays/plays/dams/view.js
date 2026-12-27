const fresh = new URL(import.meta.url).search;
const S = await import(`./story.js${fresh}`);
const { shell } = await import(`../../engine/shell.js${fresh}`);
const { dims, draw, tall } = await import(`./draw.js${fresh}`);

/** Any slope above a river that dries up: small dams give the rain time to sink in, and the ground hands it back in the dry months. */
export function mount(root) {
  const a = (s) => s / S.SECONDS, A = S.AT;
  const above = (x, u, z) => (w, h, small, t) => { const d = dims(w, h); return { x: x * w, bottom: d.low, wide: Math.min(255, w * 0.46), to: [d.x(u), d.y(typeof z === 'function' ? z(S.moment(t * S.SECONDS)) : z)] }; };
  const under = (u) => (w, h, small, t) => { const d = dims(w, h); return { x: 0.36 * w, top: d.rock + 8, wide: Math.min(330, w * 0.66), to: [d.x(u), d.y(S.table(u, S.level(t * S.SECONDS)) - 0.25)] }; };
  const bed = (m) => Math.max(S.BED + 0.1, m.river - 0.1), high = a(S.AT.rain3 + 1.6);
  return shell(root, {
    title: 'A dry river comes back', task: 'How can small dams bring a dry river back?',
    seconds: S.SECONDS, fade: a(0.4), phone: 620, height: tall,
    result: `In northern Ethiopia, people built terraces, trenches and small dams on about half of one valley's land. About ten years later its river carried <b>two thirds more water</b> in the dry months. In the valley next door, where much less was built, the river carried <b>a quarter less</b> than before.`,
    about: `<p><b>Where the numbers come from:</b> <a href="https://doi.org/10.1002/hyp.13715">a 2020 study of two neighbouring valleys</a>, Agula and Genfel, each about 500 square kilometres. It compares 2004 to 2006 with 2014 to 2016, using river gauges and a computer model, with the water taken for irrigation added back.</p>
<p><b>What the drops show:</b> before the works, about 8 of every 100 drops of rain sank down to the store in the ground, and 49 rushed off in the rainy season. Afterwards 18 sank in and 7 rushed off. The picture draws exactly that many. The other drops went back into the air, from the soil and through plants, or stayed in the soil.</p>
<p><b>The river carries less water over the whole year.</b> In Agula the yearly total fell by 70 percent, because the floods became so much smaller. The dry months gained, but people further down the river can lose water.</p>
<p><b>How the store is worked out:</b> like a leaking bucket. What sinks in raises the water, a slow loss lowers it, and whatever stands higher than the river bed drains into the river. The heights are drawn, not measured.</p>
<p><b>What it leaves out</b></p><ul><li>In Agula the dams worked together with terraces and trenches. Nobody can say how much the dams did alone.</li><li>The later years were also wetter, by about a fifth, in both valleys.</li><li>It shows two rainy seasons with dams. In Ethiopia it took about ten years.</li><li>It needs ground that lets water in, with something tighter below that holds it. Where water sinks away too deep, the river stays dry.</li><li>If pumps take out more than the rain puts back, the water in the ground sinks and the river dries up again.</li><li>Mud fills the space behind the dams, so people have to dig it out or repair them.</li><li>A river that already flowed a little in the dry months, as in Agula, gains water. Only some rivers were completely dry before.</li></ul>`,
    labels: [
      { from: a(0.3), until: a(A.rain1 + 0.4), text: ['A dry river bed', 'It has not rained for months'], place: above(0.76, S.RIVER, S.BED + 0.05) },
      { from: a(0.3), until: a(A.rain2 + 0.9), text: ['Water in the ground', 'It lies too deep to reach the river'], place: under(0.42) },
      { from: a(A.rain1 + 0.6), until: a(A.dry1 + 0.3), text: ['Rain rushes down the bare slope', 'Hardly any has time to sink in'], place: above(0.27, 0.4, S.ground(0.4) + 0.15) },
      { from: a(A.dry1 + 1.1), until: a(A.rain2 + 0.4), text: ['The river is dry again', 'soon after the rain stops'], place: above(0.76, S.RIVER, bed) },
      { from: a(A.build + 0.2), until: a(A.rain2 + 0.6), text: ['People build small dams', 'one below the other'], place: above(0.27, S.DAMS[1], S.ground(S.DAMS[1]) + S.CREST * 0.6) },
      { from: a(A.rain2 + 0.9), text: ['Each dam holds water back', 'so it has time to sink in'], place: above(0.27, S.DAMS[1], S.ground(S.DAMS[1]) + S.CREST * 0.6) },
      { from: a(A.rain2 + 1.8), until: high, text: ['The ground fills up', 'a little more with every rainy season'], place: under(0.42) },
      { from: high, text: ['The water in the ground is now higher', 'than the river bed, so it seeps in'], place: under(0.6) },
      { from: a(A.dry3 + 1), text: ['Dry months, and the river runs', 'on water from the ground'], place: above(0.76, S.RIVER, bed) },
    ],
    keep: (w, h) => { const d = dims(w, h); return [['river', [d.x(S.RIVER - S.HALF), d.y(0), 2 * S.HALF * w, -S.BED * d.px]], ...S.DAMS.map((u) => ['dam', [d.x(u - 0.1), d.y(S.ground(u) + S.CREST), 0.12 * w, S.CREST * d.px]])]; },
    draw: (c, w, h, t) => draw(c, w, h, t * S.SECONDS),
  });
}
