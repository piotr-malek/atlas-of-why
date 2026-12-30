// @ts-check
import sitemap from '@astrojs/sitemap';
import { defineConfig } from 'astro/config';

export default defineConfig({
  site: 'https://atlasofwhy.org',
  trailingSlash: 'always',
  integrations: [sitemap({ filter: (page) => !page.includes('/stories/layout-sample/') })],
});
