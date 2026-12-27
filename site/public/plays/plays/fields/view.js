const fresh = new URL(import.meta.url).search;
const S = await import(`./story.js${fresh}`);
const { shell } = await import(`../../engine/shell.js${fresh}`);
const { draw, plan: plots } = await import(`./draw.js${fresh}`);

/** Any village that shares its water and its insects: plant apart, together, or in groups. */
export function mount(root) {
  const a = (s) => s / S.SECONDS, beside = (n) => (w) => { const p = plots(w), [x, y, q] = p.boxes[n]; return p.stacked ? { x: (x + q + 8 + w) / 2, top: y + q * 0.3, wide: w - x - q - 16 } : { x: x + q / 2, top: p.band, wide: q + 8 }; };
  return shell(root, {
    title: 'Neighbours plant together', task: 'Should neighbours all plant on the same day?', fade: a(0.4), phone: 620, seconds: S.SECONDS, height: (w) => plots(w).h,
    result: '<b>Groups give farmers both things they need.</b> When neighbours cut their rice together, many insects starve. And because the groups take turns, there is water for every field. Planting apart feeds the insects. Planting all at once uses up the water.',
    about: `<p><b>The rules in the picture:</b> insects can only move to a field right beside their own. Their numbers grow by about a quarter each step, and a third of them survive on bare land. We chose the last two so that planting apart leaves three times as many insects as planting together, as <a href="https://agris.fao.org/search/en/records/6471d3b32a40512c710e7b6b">counted on Bohol</a>. With little water there is enough for half the fields at a time.</p>
<p><b>Checked against a published model:</b> <a href="https://doi.org/10.1073/pnas.1605369114">a 2017 study of rice terraces on Bali</a> works out harvests from the same two losses, pests and thirst. We used its formula for a village of 144 fields. When water is short, groups of 36 fields give about twice the harvest of planting apart, and planting all together does worst. When water is plentiful, planting all together does best. Our simple rules pick the same two winners.</p>
<p><b>Does it happen for real?</b> Satellite images in the same study show Bali's terraces as patches of fields at the same stage, in the sizes the model predicts. In the 1970s farmers there were told to plant as often as they could, each on their own dates. Within two years officials reported explosions of pests and chaos over water. Harvests recovered when farmers went back to planting together.</p>
<p><b>What it leaves out</b></p><ul><li>A real village has many more fields. Some insects fly much farther than one field, so real groups are often much larger.</li><li>Rats and other animals move from field to field too.</li><li>How large the groups should be differs from place to place. It depends on the water, the pests and the land.</li><li>Farmers near the start of a canal worry more about pests, those near the end more about water. They have to agree on a plan.</li><li>Birds and spiders that eat insects are not shown, and neither are poisons.</li></ul>`,
    labels: [
      { from: a(0.2), until: a(2.6), text: ['Fields from above', 'Insects eat crops'], place: beside(0) },
      { from: a(2.8), until: a(6.9), text: ['Planting apart', 'Insects move next door'], place: beside(0) },
      { from: a(7.1), text: ['Planting apart', `${S.VILLAGES[0].left} insects, water for all`], place: beside(0) },
      { from: a(S.ACTS[1] + 0.2), until: a(11.4), text: ['Planting together', 'All cut: insects starve'], place: beside(1) },
      { from: a(11.6), until: a(14.3), text: ['Planting together', 'All need water at once'], place: beside(1) },
      { from: a(14.5), text: ['Planting together', `${S.VILLAGES[1].left} insects, ${S.VILLAGES[1].dried} dry fields`], place: beside(1) },
      { from: a(S.ACTS[2] + 0.2), until: a(20.6), text: ['Planting in groups', 'Half now, half later'], place: beside(2) },
      { from: a(20.8), text: ['Planting in groups', `${S.VILLAGES[2].left} insects, water for all`], place: beside(2) },
    ],
    keep: (w) => plots(w).boxes.map(([x, y, p]) => ['village', [x, y - 20, p, p + 20]]),
    draw: (c, w, h, t) => draw(c, w, h, t * S.SECONDS),
  });
}
