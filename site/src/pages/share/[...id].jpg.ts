import { join } from 'node:path';
import type { APIRoute } from 'astro';
import { getCollection } from 'astro:content';
import sharp from 'sharp';
import { shareSource } from '../../seo';

export async function getStaticPaths() {
  const pages = [
    ...(await getCollection('stories')).map((e) => ['stories', e.id] as const),
    ...(await getCollection('notes')).map((e) => ['notes', e.id] as const),
  ];
  return pages.flatMap(([kind, id]) => {
    const source = shareSource(kind, id);
    return source ? [{ params: { id: `${kind}/${id}` }, props: source }] : [];
  });
}

export const GET: APIRoute = async ({ props }) => {
  const jpg = await sharp(join(process.cwd(), 'public', props.file))
    .resize(1200, 630, { fit: props.fit, background: '#ffffff' })
    .flatten({ background: '#ffffff' })
    .jpeg({ quality: 80, mozjpeg: true })
    .toBuffer();
  return new Response(new Uint8Array(jpg), { headers: { 'Content-Type': 'image/jpeg' } });
};
