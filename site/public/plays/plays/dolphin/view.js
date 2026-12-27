const fresh = new URL(import.meta.url).search;
const S = await import(`./story.js${fresh}`);
const { shell } = await import(`../../engine/shell.js${fresh}`);
const { bands, dims, draw, tall } = await import(`./draw.js${fresh}`);

/** Any dolphin in muddy water: each echo tells it how far away a fish is, and on which side. */
export function mount(root) {
  const a = (s) => s / S.SECONDS, [one, two, three, four] = S.clicks, last = S.clicks.at(-1);
  const what = (t) => S.moment(t * S.SECONDS);
  const above = (side, to) => (w, h, small, t) => { const d = dims(w, h), m = what(t), p = to(m); return { x: w * side, bottom: bands(w).top - 8, wide: Math.min(230, w * 0.47), to: [d.x(p[0]), d.y(p[1])] }; };
  const told = (w, h) => ({ x: w / 2, top: h - bands(w).low + 8, wide: Math.min(470, w - 12) });
  const prey = (m) => [m.fish[0], m.fish[1] - 0.09], brow = (m) => S.spot(m.nose, m.angle, [-0.24, -0.09]);
  return shell(root, {
    title: 'How a dolphin sees with sound', task: "How can a dolphin catch a fish it can't see?",
    seconds: S.SECONDS, fade: a(0.35), height: tall,
    result: `Irrawaddy and Ganges river dolphins click about <b>30 times a second</b> while they search. Just before the catch, bottlenose dolphins reach <b>250 to 500 clicks a second</b>. To our ears that is a buzz.`,
    about: `<p><b>How far:</b> sound travels about 1,500 metres a second in water. From a fish 6 metres away the echo is back in 8 thousandths of a second, from one 3 metres away in half that time. The picture is slowed down about 600 times.</p>
<p><b>Which side:</b> the ears sit a little apart, so the echo reaches one of them slightly earlier, and slightly louder. The sound gets to them through the jaw and the throat.</p>
<p><b>One click, then wait:</b> dolphins and their relatives <a href="https://doi.org/10.1371/journal.pone.0059284">normally wait for the echo before they click again</a>. The same study recorded Irrawaddy and Ganges river dolphins in Bangladesh: on average 33 and 30 thousandths of a second between two clicks. In that time sound gets no farther than about 25 metres and back, so they search close by. Dolphins in the open sea wait longer and search farther.</p>
<p><b>Faster near the fish:</b> measured on <a href="https://doi.org/10.1242/jeb.159913">wild Amazon river dolphins</a> taking fish, and on <a href="https://doi.org/10.1242/jeb.113415">a bottlenose dolphin and a false killer whale</a>. The river dolphins speed up more gently and don't click as fast at the end.</p>
<p><b>What sends the echo back:</b> in many fish it is mostly <a href="https://www.fao.org/4/x5818e/x5818e06.htm">the swim bladder, a bag of gas inside the body</a>.</p>
<p><b>What it leaves out</b></p><ul><li>It shows ${S.clicks.length} clicks. A real dolphin makes many more on the way to a fish.</li><li>A real dolphin also needs a moment after each echo before it clicks again.</li><li>The dolphin is no particular species. Some have a long beak, others a round head. The ears are drawn larger and farther apart than they are.</li><li>A click is strongest straight ahead. A fish off to the side sends back a weaker echo, so dolphins also move their heads to search.</li><li>The river itself echoes: the bottom, the surface and plants. The dolphin has to pick out the fish.</li></ul>`,
    labels: [
      { from: a(0.3), until: a(one.hit), text: ['A fish', 'hidden by the muddy water'], place: above(0.77, prey) },
      { from: a(0.3), until: a(one.at), text: ['A dolphin, seen from above', 'The two circles are its ears'], place: (w, h) => { const d = dims(w, h), m = S.moment(0), p = S.spot(m.nose, 0, S.EARS[0]); return { x: w * 0.25, bottom: bands(w).top - 8, wide: Math.min(230, w * 0.47), to: [d.x(p[0]), d.y(p[1])] }; } },
      { from: a(one.at + 0.05), until: a(one.back), text: ['The dolphin clicks', 'and listens for the echo'], place: above(0.25, brow) },
      { from: a(one.hit + 0.1), until: a(one.back + 0.1), text: ['Some of the sound', 'bounces off the fish'], place: above(0.77, prey) },
      { from: a(one.back), until: a(two.at), text: ['Quite far, to its left', 'The echo took a while, and the left ear heard it first'], place: told },
      { from: a(two.at), until: a(two.back), text: ['Another click'], place: above(0.3, brow) },
      { from: a(two.back), until: a(two.leave), text: ['Closer now, straight ahead', 'The echo came back sooner, to both ears at once'], place: told },
      { from: a(two.leave), until: a(three.back), text: ['The fish darts away', 'so the dolphin clicks again'], place: above(0.8, prey) },
      { from: a(three.back), until: a(four.at), text: ['Still close, but to its right', 'This time the right ear heard it first'], place: told },
      { from: a(four.at), until: a(last.back), text: ['Click, click, click', 'The closer the fish, the sooner each echo is back'], place: told },
      { from: a(S.BITE + 0.6), text: ['Eaten, without seeing it', 'The wait for the echo told it how far. The ear that heard it first told it which side.'], place: told },
    ],
    keep: (w, h, t) => { const d = dims(w, h), m = what(t), box = (p, r) => [d.x(p[0]) - r * d.px, d.y(p[1]) - r * d.px, 2 * r * d.px, 2 * r * d.px]; return [['dolphin', box(S.spot(m.nose, m.angle, [-0.25, 0]), 0.24)], ['dolphin', box(S.spot(m.nose, m.angle, [-0.9, 0]), 0.3)], ['dolphin', box(S.spot(m.nose, m.angle, [-2.1, 0]), 0.25)], ...(m.eaten ? [] : [['fish', box(m.fish, 0.2)]])]; },
    draw: (c, w, h, t) => draw(c, w, h, t * S.SECONDS),
  });
}
