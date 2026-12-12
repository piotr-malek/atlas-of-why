import rss from '@astrojs/rss';
import { getCollection } from 'astro:content';
import { SITE } from '../site';

export async function GET(context) {
  const stories = (await getCollection('stories')).filter((s) => !s.data.placeholder);
  return rss({
    title: SITE.name,
    description: SITE.tagline,
    site: new URL(import.meta.env.BASE_URL, context.site),
    items: stories.map((s) => ({
      title: s.data.title,
      description: s.data.dek,
      pubDate: s.data.published,
      link: `stories/${s.id}/`,
    })),
  });
}
