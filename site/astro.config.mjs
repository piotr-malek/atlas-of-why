// @ts-check
import { readdirSync, readFileSync } from 'node:fs';
import sitemap from '@astrojs/sitemap';
import { defineConfig } from 'astro/config';

/** @type {Record<string, string>} */
const verified = {};
for (const kind of ['stories', 'notes']) {
  const folder = new URL(`./src/content/${kind}/`, import.meta.url);
  for (const file of readdirSync(folder).filter((f) => f.endsWith('.md'))) {
    const date = readFileSync(new URL(file, folder), 'utf8').match(/^last_verified: ['"]?(\d{4}-\d{2}-\d{2})/m)?.[1];
    if (date) verified[`/${kind}/${file.slice(0, -3)}/`] = date;
  }
}

export default defineConfig({
  site: 'https://atlasofwhy.org',
  trailingSlash: 'always',
  integrations: [
    sitemap({
      filter: (page) => !page.includes('/layout-sample'),
      serialize: (item) => ({ ...item, lastmod: verified[new URL(item.url).pathname] }),
    }),
  ],
});
