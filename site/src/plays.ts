import PLAYS from './plays.json';
import { url } from './site';

interface Play {
  play: string;
  after: string | null;
  alt: string;
  caption: string;
  width: number;
  height: number;
}

const notes = PLAYS.notes as Record<string, Play>;
const escape = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

export const hasPlay = (id: string) => id in notes;
export const playScript = url(`plays/engine/why-play.js?v=${PLAYS.version}`);

/** Puts a note's animation after the paragraph it belongs to, or first. The picture inside shows without JavaScript. */
export function withPlay(html: string, id: string): string {
  const p = notes[id];
  if (!p) return html;
  const tag =
    `<why-play play="${p.play}"><img src="${url(`plays/still/${p.play}.webp`)}" alt="${escape(p.alt)}" width="${p.width}" height="${p.height}" loading="lazy" />` +
    `<p>${escape(p.caption)}</p></why-play>`;
  if (!p.after) return tag + html;
  const paras = html.split('</p>');
  const plain = (s: string) => s.replace(/ ?<sup>[\s\S]*?<\/sup>/g, '').replace(/&#39;|&#x27;|’/g, "'");
  const spots = paras.flatMap((s, i) => (plain(s).includes(p.after!) ? [i] : []));
  if (spots.length !== 1) throw new Error(`${id}: the paragraph its animation follows was found ${spots.length} times`);
  paras[spots[0] + 1] = tag + (paras[spots[0] + 1] ?? '');
  return paras.join('</p>');
}
