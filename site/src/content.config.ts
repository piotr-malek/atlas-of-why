import { defineCollection } from 'astro:content';
import { glob } from 'astro/loaders';
import { z } from 'astro/zod';

const point = z.object({ lat: z.number().min(-90).max(90), lon: z.number().min(-180).max(180) });

const words = (max: number) => z.string().refine((s) => s.trim().split(/\s+/).length <= max, `at most ${max} words`);

const stories = defineCollection({
  loader: glob({ pattern: '**/*.md', base: './src/content/stories' }),
  schema: z.object({
    title: z.string().max(90),
    dek: words(30),
    placeholder: z.boolean().default(false),
    season: z.string(),
    system: z.string(),
    half: z.enum(['indian_ocean', 'pacific', 'inland']),
    basin_id: z.string().optional(),
    forces: z.array(z.string()).min(1).max(3),
    point_id: z.string(),
    pin: point,
    viewpoints: z
      .array(point.extend({ name: z.string(), note: z.string() }))
      .max(3)
      .default([]),
    hero: z
      .object({
        src: z.string(),
        alt: z.string(),
        credit: z.string(),
        license: z.enum(['PD', 'CC0', 'CC BY 2.0', 'CC BY 3.0', 'CC BY 4.0', 'CC BY-SA 2.0', 'CC BY-SA 3.0', 'CC BY-SA 4.0']),
        source_url: z.url(),
      })
      .optional(),
    when_to_see: z.string().optional(),
    place: z.object({ name: z.string(), region: z.string(), country: z.string() }).optional(),
    visit: z
      .object({
        see: z.string().optional(),
        getting_there: z.string().optional(),
        best_time: z.string().optional(),
        good_to_know: z.string().optional(),
        now_low: z.string().optional(),
        now_usual: z.string().optional(),
        now_high: z.string().optional(),
      })
      .optional(),
    figures: z
      .array(z.object({ value: z.string().max(12), label: z.string().max(60) }))
      .max(4)
      .default([]),
    notice: z.array(z.string()).min(3).max(5),
    open_questions: z.array(z.string()).max(8).default([]),
    threads: z
      .object({
        deeper: z.array(z.string()).default([]),
        wider: z.array(z.string()).default([]),
        upstream: z.array(z.string()).default([]),
        downstream: z.array(z.string()).default([]),
      })
      .default({ deeper: [], wider: [], upstream: [], downstream: [] }),
    twins: z
      .array(z.object({ title: z.string(), slug: z.string().optional(), url: z.url().optional(), note: z.string() }))
      .default([]),
    go_with_locals: z.array(z.object({ name: z.string(), url: z.url(), note: z.string() })).default([]),
    sources: z
      .array(
        z.object({
          title: z.string(),
          url: z.url(),
          archived_url: z.url().optional(),
          family: z.enum(['wikipedia', 'official', 'scholarly', 'historical', 'press', 'ngo', 'travel', 'other', 'dataset']),
          accessed: z.coerce.date(),
        }),
      )
      .min(1),
    sensitivity: z.enum(['low', 'medium', 'high']).default('low'),
    disputed: z.boolean().default(false),
    published: z.coerce.date(),
    last_verified: z.coerce.date(),
    corrections: z.array(z.object({ date: z.coerce.date(), note: z.string() })).default([]),
  }),
});

const source = z.object({
  title: z.string(),
  url: z.url(),
  archived_url: z.url().optional(),
  family: z.enum(['wikipedia', 'official', 'scholarly', 'historical', 'press', 'ngo', 'travel', 'other', 'dataset']),
  accessed: z.coerce.date(),
});

const notes = defineCollection({
  loader: glob({ pattern: '**/*.md', base: './src/content/notes' }),
  schema: z.object({
    title: z.string().max(90),
    diagram: z.array(z.array(z.string()).min(2).max(4)).max(3).default([]),
    sources: z.array(source).min(1),
    published: z.coerce.date(),
    last_verified: z.coerce.date(),
  }),
});

export const collections = { stories, notes };
