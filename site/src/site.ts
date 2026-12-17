export const SITE = {
  name: 'Atlas of Why',
  tagline: 'The geography behind the places you visit.',
  promise: 'Every sentence is sourced. Where sources run out, we say so.',
  repo: 'https://github.com/piotr-malek/atlas-of-why',
  correctionsEmail: 'atlasofwhyhq@gmail.com' as string | null,
  mapStyle: 'https://tiles.openfreemap.org/styles/liberty',
};

export const SEASONS: Record<string, { name: string; colour: string }> = {
  s01: { name: 'Living with Water', colour: '#1d6b8f' },
};

export const url = (path: string) => `${import.meta.env.BASE_URL}${path.replace(/^\//, '')}`;

export const CLIMATE = { rainyMonthMm: 150, staleDays: 10 };
