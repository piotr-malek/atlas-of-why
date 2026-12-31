import { join } from 'node:path';
import type { APIRoute } from 'astro';
import { getCollection } from 'astro:content';
import sharp from 'sharp';
import { shareSource } from '../../seo';

const SIZES = { card: [720, 480], pin: [112, 112] } as const;

export async function getStaticPaths() {
  const stories = await getCollection('stories');
  return stories.flatMap(({ id }) => {
    const source = shareSource('stories', id);
    return source ? Object.entries(SIZES).map(([name, size]) => ({ params: { name: `${id}-${name}` }, props: { file: source.file, size } })) : [];
  });
}

export const GET: APIRoute = async ({ props }) => {
  const webp = await sharp(join(process.cwd(), 'public', props.file)).resize(props.size[0], props.size[1], { fit: 'cover' }).webp({ quality: 76 }).toBuffer();
  return new Response(new Uint8Array(webp), { headers: { 'Content-Type': 'image/webp' } });
};
