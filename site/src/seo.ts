import PHOTOS from './photos.json';
import PLAYS from './plays.json';
import SEO from './seo.json';
import { SITE, url } from './site';

interface Entry {
  title?: string;
  description?: string;
}

const entries = SEO as { home: Entry; stories: Record<string, Entry>; notes: Record<string, Entry> };
export const homeSeo = entries.home;
export const storySeo = (id: string): Entry => entries.stories[id] ?? {};
export const noteSeo = (id: string): Entry => entries.notes[id] ?? {};

const photos = PHOTOS as Record<string, { hero?: { src: string; alt: string } }>;
const plays = PLAYS.notes as Record<string, { play: string }>;

/** The file in public/ that a page's share image is cut from; pages without one use the site card. */
export function shareSource(kind: 'stories' | 'notes', id: string): { file: string; fit: 'cover' | 'contain' } | undefined {
  if (kind === 'notes') return id in plays ? { file: `plays/still/${plays[id].play}.webp`, fit: 'contain' } : undefined;
  const src = photos[id]?.hero?.src;
  return src && !/^https?:/.test(src) ? { file: src, fit: 'cover' } : undefined;
}

export const sharePath = (kind: 'stories' | 'notes', id: string) =>
  shareSource(kind, id) ? `share/${kind}/${id}.jpg` : 'share.jpg';

/** The opening sentences of a text, as plain words, up to the length a search result shows. */
export function opening(md: string, max = 160): string {
  const text = md
    .replace(/^\[\^\d+\]:.*$/gm, '')
    .replace(/ ?\[\^\d+\]/g, '')
    .replace(/\[([^\]]+)\]\([^)]*\)/g, '$1')
    .replace(/[*_`]/g, '')
    .replace(/\s+/g, ' ')
    .trim();
  let out = '';
  for (const sentence of text.split(/(?<=[.!?])\s+/)) {
    if (`${out} ${sentence}`.trim().length > max) break;
    out = `${out} ${sentence}`.trim();
  }
  return out || `${text.slice(0, max).replace(/[\s,;:]+\S*$/, '')}…`;
}

export const organization = (site: URL) => ({ '@type': 'Organization', name: SITE.name, url: site.href, logo: new URL(url('logo.png'), site).href });

export const breadcrumbs = (items: { name: string; url: string }[]) => ({
  '@type': 'BreadcrumbList',
  itemListElement: items.map((item, i) => ({ '@type': 'ListItem', position: i + 1, name: item.name, item: item.url })),
});

export const jsonLdHtml = (data: unknown) => JSON.stringify(data).replace(/</g, '\\u003c');
