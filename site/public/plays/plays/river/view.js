const fresh = new URL(import.meta.url).search;
const { AT, CREST, DEEP, HIGH, LEFT, MID, OLD, RIGHT, SECONDS, moment, river, share } = await import(`./story.js${fresh}`);
const { shell } = await import(`../../engine/shell.js${fresh}`);
const { cut, dims } = await import(`./cut.js${fresh}`);

/** Any silt-laden river between banks: why its bed rises above the land, and where it goes when a bank breaks. */
export function mount(root) {
  let old = false;
  const X = (w, u) => w * (old ? 1 - u : u), plain = () => !old, near = () => old;
  const above = (x, wide, to) => (w, h, s) => { const d = dims(w, h); return { x: X(w, x), bottom: d.low, wide: s ? Math.min(108, w * 0.31) : wide, to: [X(w, to[0]), d.y(to[1])] }; };
  const below = (x, wide, to) => (w, h, s) => { const d = dims(w, h); return { x: X(w, s ? x[1] : x[0]), top: d.base + (s ? 50 : 62), wide: s ? 120 : wide, to: [X(w, to[0]), d.y(to[1])] }; };
  const middle = (up, wide) => (w, h, s) => { const d = dims(w, h); return { x: w * MID, bottom: d.y(up), wide: s ? 200 : wide }; };
  return shell(root, {
    title: 'When a river jumps out of its bed', task: 'Why do rivers sometimes jump to a new course?',
    seconds: SECONDS, fade: share(0.6), phone: 620, height: (w) => (w < 620 ? 420 : Math.round(Math.min(450, w * 0.56))),
    choices: ['No old bed nearby', 'An old bed nearby'], pick: (i) => { old = i === 1; return share(AT.eat - 0.9); },
    result: `How long this takes differs a lot from river to river. The Kosi, in Nepal and India, has jumped about once <b>every 28 years</b>. The Mississippi, in the United States, has jumped about <b>four times in 5,000 years</b>.`,
    about: `<p><b>When a river is ready to jump:</b> on average, once silt has lifted it above the land beside it by <a href="https://doi.org/10.1016/j.geomorph.2007.04.022">about the depth of its own channel</a>. How steeply the land falls away beside the river <a href="https://doi.org/10.1038/s41586-024-07964-2">matters too</a>.</p>
<p><b>New bed or old bed:</b> both happen. <a href="https://www.nature.com/articles/s41467-020-15859-9">A 2020 study of 63 jumps</a> in South America, the Himalayan plains and New Guinea saw everything from rivers taking an abandoned bed again to rivers building a new one. <a href="https://par.nsf.gov/servlets/purl/10342909">A 2022 study</a> says rivers seem to take an existing channel first, and spread over the land when there is none nearby or it is too small. Many do both on the way.</p>
<p><b>How fast:</b> the times between jumps are collected in <a href="https://repository.tudelft.nl/file/File_44672759-1f1c-43ad-afd1-be18236adf33?preview=1">a study of a river in Bolivia</a>. The drawing gives no years, because the amount of silt differs so much between rivers.</p>
<p><b>How high:</b> the bed of the Kosi stood about 4 m above the land where it broke out in 2008 (Sinha 2009, cited in <a href="https://home.iitk.ac.in/~rsinha/Publication/2013_Kosi_Geology.pdf">a 2013 study in Geology</a>). China's Yellow River flows <a href="https://www.frontiersin.org/journals/ecology-and-evolution/articles/10.3389/fevo.2023.1330749/full">4 to 6 m</a> above the land today.</p>
<p><b>What it leaves out</b></p><ul><li>The slice is not to scale. Real banks can stand many kilometres apart, and heights are stretched.</li><li>It shows 7 floods. A real river needs many more.</li><li>Not every river rises. It happens where a river brings more silt than it can carry on.</li><li>Rivers jump without banks built by people too. They build their own low banks from silt.</li><li>A flood can also run over the top of a bank, or seep through it. The drawing shows only a bank worn away from the side.</li><li>Not every break moves the river for good. Sometimes the river stays, and often people close the gap.</li><li>A new bed can take years to form, with many small channels at first.</li><li>After the break, water still runs through the gap. The last part shows the river a little further downstream.</li></ul>`,
    labels: [
      { from: share(0.4), until: share(AT.dry), when: near, text: ['An old bed', 'The river flowed here long ago'], place: below([0.82, 0.8], 265, [OLD, -0.9]) },
      { from: share(AT.flood + 0.5), until: share(AT.banks + 0.7), text: ['A muddy river floods', 'Water spreads wide and leaves a little silt everywhere'], place: middle(1.6, 260) },
      { from: share(AT.banks + 1.4), until: share(AT.dry), text: ['People build banks', 'to keep the floods in'], place: above(0.17, 200, [LEFT, CREST]) },
      { from: share(AT.silt + 1.1), text: ['Each flood drops its silt', 'Now it stays between the banks, layer on layer'], place: below([0.36, 0.3], 250, [0.38, 0.3]) },
      { from: share(AT.high), until: share(AT.dry), text: ['The bed is now higher', 'than the land outside'], place: (w, h, s, t) => above(0.5, 200, [river(moment(t * SECONDS).moved), HIGH - DEEP])(w, h, s) },
      { from: share(AT.eat), until: share(AT.out + 0.4), text: ['The river shifts sideways', 'and eats into a bank until only a thin strip is left'], place: above(0.83, 225, [RIGHT + 0.02, 3.6]) },
      { from: share(AT.out + 0.6), text: ['The bank breaks', 'The whole river runs down to lower land'], place: above(0.83, 225, [RIGHT + 0.01, 1.2]) },
      { from: share(AT.out + 3), until: share(AT.dry + 1), when: plain, text: ['The water spreads out', 'It has no bed here yet'], place: below([0.82, 0.8], 265, [OLD, -0.1]) },
      { from: share(AT.dry + 1.2), until: share(AT.fresh + 0.5), when: plain, text: ['The river digs a new bed', 'where the most water runs'], place: below([0.82, 0.8], 265, [OLD, -0.9]) },
      { from: share(AT.dry + 0.2), until: share(AT.fresh + 0.5), when: near, text: ['The river takes its old bed', 'and digs it deeper'], place: below([0.82, 0.8], 265, [OLD, -0.9]) },
      { from: share(AT.dry + 2.4), text: ['The bed it left is dry', "Water can't climb back up"], place: above(0.46, 215, [0.67, 2.65]) },
      { from: share(AT.fresh + 1.2), text: ['Now this bed rises', 'flood by flood, until the next jump'], place: below([0.82, 0.8], 265, [OLD, -1.2]) },
    ],
    draw: (c, w, h, t) => cut(c, w, h, t * SECONDS, old),
  });
}
