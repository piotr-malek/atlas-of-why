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

export interface PlaceRow {
  point_id: string;
  basin_id: number | null;
  main_basin_id: number | null;
  outlet_sea: string | null;
  half: 'indian_ocean' | 'pacific' | 'inland';
  systems: string[];
  override: string | null;
}

const placeRows = readJson<PlaceRow[]>('marts/mart_entry_place.json', []);

const HALF_NAMES = { indian_ocean: 'the Indian Ocean side of Asia', pacific: 'the Pacific side of Asia' };

const seaName = (sea: string) =>
  sea === sea.toUpperCase() ? sea.charAt(0) + sea.slice(1).toLowerCase().replace(/ (\w)/g, (m) => m.toUpperCase()) : sea;

export function placeLine(pointId: string | undefined): string | null {
  const row = placeRows.find((r) => r.point_id === pointId);
  if (!row) return null;
  if (row.half === 'inland') return 'Water here never reaches the sea: it drains into an inland basin.';
  const sea = row.outlet_sea ? `the ${seaName(row.outlet_sea).replace(/^the /i, '')}` : 'the sea';
  return `Water here drains to ${sea}, on ${HALF_NAMES[row.half]}.`;
}

export interface WaterRow {
  point_id: string;
  water_share_500m: number;
  permanent_share_500m: number;
  seasonal_share_500m: number;
  water_share_2km: number;
  permanent_share_2km: number;
  seasonal_share_2km: number;
  seasonal_months_2km: number | null;
  pin_months: number | null;
  overlay_bounds: [number, number, number, number];
}

export interface Overlay {
  url: string;
  bounds: [number, number, number, number];
}

const waterRows = readJson<WaterRow[]>('marts/mart_entry_water_seasonality.json', []);

export function waterFor(pointId: string | undefined): WaterRow | null {
  return waterRows.find((r) => r.point_id === pointId) ?? null;
}

export function overlayFor(pointId: string | undefined, base: string): Overlay | null {
  const row = waterFor(pointId);
  if (!row || !existsSync(join('public', 'overlays', `${row.point_id}.webp`))) return null;
  return { url: `${base}overlays/${row.point_id}.webp`, bounds: row.overlay_bounds };
}

export function waterLine(row: WaterRow): string | null {
  const pct = (v: number) => Math.round(v * 100);
  if (row.water_share_2km < 0.02) return null;
  const parts = [`Within 2 km of the pin, water covers about ${pct(row.water_share_2km)}% of the ground in an average year`];
  const detail: string[] = [];
  if (row.permanent_share_2km >= 0.01) detail.push(`${pct(row.permanent_share_2km)}% all year round`);
  if (row.seasonal_share_2km >= 0.01)
    detail.push(
      `${pct(row.seasonal_share_2km)}% for part of the year` +
        (row.seasonal_months_2km ? ` (typically ${Math.round(row.seasonal_months_2km)} months)` : ''),
    );
  let line = parts[0] + (detail.length ? `: ${detail.join(' and ')}.` : '.');
  if (row.pin_months && row.pin_months > 0)
    line += ` At the pin itself, water lies about ${row.pin_months} ${row.pin_months === 1 ? 'month' : 'months'} a year.`;
  return line;
}
