export interface Section {
  id: string;
  head: string;
  paras: string[];
}

export interface Layout {
  opening: string[];
  sections: Section[];
  rest: string;
}

export interface Pin {
  name: string;
  lat: number;
  lon: number;
}

const paras = (html: string) =>
  html
    .split(/(?<=<\/p>|<\/ul>|<\/ol>|<\/blockquote>)/)
    .map((p) => p.trim())
    .filter(Boolean);

export function layout(html: string): Layout {
  const cut = html.search(/<section class="questions"/);
  const main = cut >= 0 ? html.slice(0, cut) : html;
  const rest = cut >= 0 ? html.slice(cut) : '';
  const [opening, ...chunks] = main.split(/(?=<h2 id=")/);
  const sections = chunks.map((chunk) => {
    const end = chunk.indexOf('</h2>') + '</h2>'.length;
    return { id: chunk.match(/^<h2 id="([^"]+)"/)?.[1] ?? '', head: chunk.slice(0, end), paras: paras(chunk.slice(end)) };
  });
  return { opening: paras(opening), sections, rest };
}

const escapeRe = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
const SKIP = new Set(['a', 'h1', 'h2', 'h3', 'summary', 'sup', 'button', 'q']);

export function markPlaces(html: string, pins: Pin[], mapId: string): string {
  const todo = new Map(pins.map((p, i) => [p.name, i + 1]));
  const stop = html.search(/<section (class="questions"|data-footnotes)/);
  const head = stop >= 0 ? html.slice(0, stop) : html;
  const tail = stop >= 0 ? html.slice(stop) : '';
  const skipping: string[] = [];
  const out = head.replace(/<\/?([a-z0-9]+)[^>]*>|[^<]+/gi, (token, tag: string | undefined) => {
    if (tag) {
      const name = tag.toLowerCase();
      if (SKIP.has(name)) {
        if (token.startsWith('</')) skipping.pop();
        else if (!token.endsWith('/>')) skipping.push(name);
      }
      return token;
    }
    if (skipping.length || todo.size === 0) return token;
    const found = [...todo]
      .map(([name, n]) => {
        const m = new RegExp(`(^|[^\\w])(${escapeRe(name)})(?![\\w])`).exec(token);
        return m ? { start: m.index + m[1].length, name, n } : null;
      })
      .filter((f): f is { start: number; name: string; n: number } => f !== null)
      .sort((a, b) => a.start - b.start || b.name.length - a.name.length);
    let text = '';
    let last = 0;
    for (const f of found) {
      if (f.start < last) continue;
      text +=
        token.slice(last, f.start) +
        `<a class="place-ref" id="place-${f.n}" href="#where" data-place="${f.n}" data-map="${mapId}">${f.name}</a>`;
      last = f.start + f.name.length;
      todo.delete(f.name);
    }
    return text + token.slice(last);
  });
  return out + tail;
}

export function sentenceWith(md: string, name: string): string | undefined {
  const body = md
    .replace(/^---[\s\S]*?---/, '')
    .split('## Questions readers ask')[0]
    .replace(/\[\^\d+\]:.*$/gm, '')
    .replace(/\[\^\d+\]/g, '')
    .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
    .replace(/^#+ .*$/gm, '')
    .replace(/[*_`]/g, '');
  const sentences = body.split(/(?<=[.!?])\s+/).map((s) => s.replace(/\s+/g, ' ').trim());
  return sentences.find((s) => new RegExp(`(^|[^\\w])${escapeRe(name)}(?![\\w])`).test(s));
}

const plain = (md: string) =>
  md
    .replace(/\s*\[\^\d+\]/g, '')
    .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
    .replace(/[*_`]/g, '')
    .trim();

export const firstParagraph = (md: string) => plain(md.split(/\n\s*\n/).find((p) => p.trim() && !p.startsWith('#')) ?? '');
