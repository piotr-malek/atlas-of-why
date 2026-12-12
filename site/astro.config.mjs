// @ts-check
import sitemap from '@astrojs/sitemap';
import { defineConfig } from 'astro/config';

export default defineConfig({
  site: 'https://piotr-malek.github.io',
  base: '/atlas-of-why',
  trailingSlash: 'always',
  integrations: [sitemap({ filter: (page) => !page.includes('/stories/layout-sample/') })],
});
