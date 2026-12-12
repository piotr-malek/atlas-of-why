import { existsSync, readFileSync } from 'node:fs';
import { join, resolve } from 'node:path';

const DATA_BRANCH = resolve(process.env.ATLAS_DATA_BRANCH ?? '../data/databranch');

function readJson<T>(relative: string, fallback: T): T {
  const path = join(DATA_BRANCH, relative);
  return existsSync(path) ? (JSON.parse(readFileSync(path, 'utf-8')) as T) : fallback;
}

export interface SpaceMonth {
  month: string;
  scene_date: string | null;
  water_fraction: number | null;
  typical_water_fraction: number | null;
  typical_years: number;
}

export interface SpaceRow {
  point_id: string;
  latest_scene_id: string;
  latest_scene_date: string;
  latest_water_fraction: number;
  last_12_months: SpaceMonth[];
  as_of: string;
}

export interface SpaceImage {
  file: string;
  scene_id: string;
  datetime: string;
  water_fraction: number | null;
}

export interface Space {
  row: SpaceRow;
  image: SpaceImage | null;
}

const spaceRows = readJson<SpaceRow[]>('marts/mart_entry_space.json', []);
const spaceImages = readJson<Record<string, SpaceImage>>('state/space_images.json', {});

export function spaceFor(pointId: string | undefined): Space | null {
  const row = spaceRows.find((r) => r.point_id === pointId);
  if (!row) return null;
  const image = spaceImages[row.point_id];
  const onDisk = image && existsSync(join('public', 'space', image.file));
  return { row, image: onDisk ? image : null };
}
