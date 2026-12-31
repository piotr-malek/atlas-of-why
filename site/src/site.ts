export const SITE = {
  name: 'Atlas of Why',
  tagline: 'The geography behind the places you visit.',
  promise: 'Every sentence is sourced. Where sources run out, we say so.',
  repo: 'https://github.com/piotr-malek/atlas-of-why',
  correctionsEmail: 'atlasofwhyhq@gmail.com' as string | null,
  mapStyle: 'https://tiles.openfreemap.org/styles/positron',
};

export const url = (path: string) => `${import.meta.env.BASE_URL}${path.replace(/^\//, '')}`;

export const CLIMATE = { staleDays: 10 };
