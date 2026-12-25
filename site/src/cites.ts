export interface Cite {
  title: string;
  url: string;
  quote?: string;
  gloss?: string;
  asOf?: string;
}

const DEF_LINE = /^\[\^(\d+)\]:[ \t]?(.*)$/gm;
const CITE = /(.+?): "(.*?)"(?: \(machine translation: "(.*?)"\))? <(\S+?)>(?: · |$)/g;
const DATA_FACT = /^(.+?), as of (.+?)\. <(\S+?)>$/;
const CLUSTER = /\[\^(\d+)\](?:[ \t]*\[\^\d+\])*/g;
const REF = String.raw`<sup><a href="#user-content-fn-(\d+)"[^>]*data-footnote-ref[^>]*>[^<]*</a></sup>`;
const HTML_CLUSTER = new RegExp(`${REF}(?:\\s*${REF})*`, 'g');

const escape = (s: string) => s.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');
const unmark = (s: string) => s.replace(/\*([^*]+)\*/g, '$1').replace(/_([^_]+)_/g, '$1');
const nums = (s: string, ref: RegExp) => [...s.matchAll(ref)].map((m) => m[1]);
export const host = (url: string) => {
  try {
    return new URL(url).hostname.replace(/^www\./, '');
  } catch {
    return '';
  }
};

// The publisher writes each footnote as `Title: "quote" <url>`, several joined by " · ".
export function parseDefs(md: string): Map<string, Cite[]> {
  const defs = new Map<string, Cite[]>();
  for (const [, num, text] of md.matchAll(DEF_LINE)) {
    const fact = text.match(DATA_FACT);
    if (fact) {
      defs.set(num, [{ title: fact[1], asOf: fact[2], url: fact[3] }]);
      continue;
    }
    const cites = [...text.matchAll(CITE)].map((m) => ({ title: m[1].trim(), quote: unmark(m[2]), gloss: m[3], url: m[4] }));
    const url = text.match(/<(\S+)>/)?.[1] ?? '';
    defs.set(num, cites.length ? cites : [{ title: text.replace(/<\S+>/, '').trim() || url, url }]);
  }
  return defs;
}

// The writer repeats a sentence's marker on the sentence before it when that one only leads in.
function refGroups(md: string): { nums: string[]; keep: boolean }[] {
  const text = md.replace(DEF_LINE, '');
  const found = [...text.matchAll(CLUSTER)].map((m) => ({
    nums: nums(m[0], /\[\^(\d+)\]/g),
    start: m.index,
    end: m.index + m[0].length,
  }));
  return found.map((g, i) => {
    const next = found[i + 1];
    const repeated = next && next.nums.join() === g.nums.join() && !text.slice(g.end, next.start).includes('\n\n');
    return { nums: g.nums, keep: !repeated };
  });
}

function markerHtml(k: number, id: string, cites: Cite[], label?: string): string {
  const seen = new Set<string>();
  const items = cites
    .filter((c) => {
      const key = `${c.url}|${c.quote ?? ''}`;
      if (seen.has(key)) return false;
      seen.add(key);
      return true;
    })
    .map((c) => {
      const quote = c.quote ? `<q class="cite-quote">${escape(c.quote)}</q>` : '';
      const gloss = c.gloss ? `<span class="cite-gloss">Machine translation: “${escape(c.gloss)}”</span>` : '';
      const asOf = c.asOf ? `, as of ${escape(c.asOf)}` : '';
      const where = host(c.url) ? ` <span class="cite-host">${escape(host(c.url))}</span>` : '';
      return `<span class="cite-item">${quote}${gloss}<span class="cite-src"><a href="${escape(c.url)}">${escape(c.title)}</a>${asOf}${where}</span></span>`;
    })
    .join('');
  return (
    `<sup class="cite"><button type="button" class="cite-btn" popovertarget="${id}" aria-label="Where this comes from (${k})">${label ?? k}</button></sup>` +
    `<span popover id="${id}" class="cite-pop" role="dialog" aria-label="Where this comes from">` +
    `<span class="cite-head"><span>Where this comes from</span><button type="button" class="cite-close" popovertarget="${id}" popovertargetaction="hide" aria-label="Close">×</button></span>` +
    `${items}</span>`
  );
}

export interface Cited {
  html: string;
  count: number;
}

export function citeHtml(html: string, md: string, prefix: string): Cited {
  const defs = parseDefs(md);
  const groups = refGroups(md);
  let g = 0;
  let k = 0;
  const out = html
    .replace(/<section data-footnotes[\s\S]*?<\/section>/, '')
    .replace(HTML_CLUSTER, (cluster) => {
      const found = nums(cluster, /fn-(\d+)"/g);
      const group = groups[g++];
      if (!group || group.nums.join() !== found.join())
        throw new Error(`${prefix}: marker cluster ${g} is [${found}] in the HTML but [${group?.nums}] in the text`);
      if (!group.keep) return '';
      k += 1;
      return markerHtml(k, `cite-${prefix}-${k}`, found.flatMap((n) => defs.get(n) ?? []));
    });
  return { html: out, count: k };
}

export function citeLine(text: string, md: string, prefix: string, start: number, label?: string): Cited {
  const defs = parseDefs(md);
  let k = start;
  let html = '';
  let last = 0;
  for (const m of text.matchAll(CLUSTER)) {
    const [, before, lastWord] = text.slice(last, m.index).match(/^([\s\S]*?)(\S*\s*)$/)!;
    k += 1;
    const marker = markerHtml(k, `cite-${prefix}-${k}`, nums(m[0], /\[\^(\d+)\]/g).flatMap((n) => defs.get(n) ?? []), label);
    html += `${escape(before)}<span class="cite-keep">${escape(lastWord)}${marker}</span>`;
    last = m.index + m[0].length;
  }
  return { html: html + escape(text.slice(last)), count: k };
}

export function citeCounts(...mds: string[]): Map<string, number> {
  const counts = new Map<string, number>();
  for (const md of mds)
    for (const cites of parseDefs(md).values())
      for (const c of cites) counts.set(c.url, (counts.get(c.url) ?? 0) + 1);
  return counts;
}
