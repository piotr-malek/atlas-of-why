import { existsSync, readFileSync } from 'node:fs';
import { join, resolve } from 'node:path';
import { CLIMATE } from './site';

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

export interface WaterMonths {
  years: [number, number];
  bounds: [number, number, number, number];
  months: { month: number; water_share: number; hidden_share: number }[];
  frames: string[];
}

export function monthsFor(pointId: string | undefined, base: string): WaterMonths | null {
  if (!pointId) return null;
  const path = join('public', 'overlays', pointId, 'months.json');
  if (!existsSync(path)) return null;
  const data = JSON.parse(readFileSync(path, 'utf-8')) as Omit<WaterMonths, 'frames'>;
  const frames = data.months.map((m) => `${base}overlays/${pointId}/month-${String(m.month).padStart(2, '0')}.webp`);
  return { ...data, frames };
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

export interface ClimateMonth {
  month: number;
  rain_mm: number;
  tmax_c: number | null;
  tmin_c: number | null;
}

export interface ClimateRow {
  point_id: string;
  months: ClimateMonth[];
  annual_rain_mm: number;
  wettest_month: number;
  driest_month: number;
  season_start_month: number;
  data_end: string | null;
  season_start: string | null;
  season_rain_mm: number | null;
  season_normal_mm: number | null;
  season_pct_of_normal: number | null;
  recent_rain_mm: number | null;
  recent_normal_mm: number | null;
  recent_pct_of_normal: number | null;
  as_of: string;
}

const climateRows = readJson<ClimateRow[]>('marts/mart_entry_climate.json', []);

interface VerifiedRow {
  slug: string;
  last_checked: string;
  missing: number;
  all_present: boolean;
}

const verifiedRows = readJson<VerifiedRow[]>('marts/mart_entry_verified.json', []);

/** The weekly source watch's last check, when it found every cited quote [C25]; else the date in the entry. */
export function lastVerified(slug: string, fromEntry: Date): Date {
  const row = verifiedRows.find((r) => r.slug === slug);
  if (!row || !row.all_present) return fromEntry;
  const checked = new Date(row.last_checked);
  return checked > fromEntry ? checked : fromEntry;
}

interface FactRow {
  point_id: string;
  kind: string;
  text: string;
}

const factRows = readJson<FactRow[]>('marts/mart_entry_facts.json', []);

export function factFor(pointId: string | undefined, kind: string): string | null {
  return factRows.find((r) => r.point_id === pointId && r.kind === kind)?.text ?? null;
}

export function climateFor(pointId: string | undefined): ClimateRow | null {
  return climateRows.find((r) => r.point_id === pointId) ?? null;
}

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];

export const monthName = (month: number, style: 'short' | 'long' = 'short') =>
  style === 'long' ? MONTHS[month - 1] : MONTHS[month - 1].slice(0, 3);

function monthRuns(months: number[]): number[][] {
  const set = new Set(months);
  if (set.size === 12) return [[1, 12]];
  const start = [...set].sort((a, b) => a - b).find((m) => !set.has(m === 1 ? 12 : m - 1));
  const runs: number[][] = [];
  for (let i = 0, m = start ?? 1; i < 12; i++, m = (m % 12) + 1) {
    if (!set.has(m)) continue;
    const prev = m === 1 ? 12 : m - 1;
    if (set.has(prev) && runs.length) runs[runs.length - 1][1] = m;
    else runs.push([m, m]);
  }
  return runs;
}

const runLength = ([a, b]: number[]) => ((b - a + 12) % 12) + 1;

export function rainyMonthsLine(row: ClimateRow): string {
  const rainy = row.months.filter((m) => m.rain_mm >= CLIMATE.rainyMonthMm).map((m) => m.month);
  const wettest = monthName(row.wettest_month, 'long');
  const driest = monthName(row.driest_month, 'long');
  if (rainy.length === 0) return `No month averages ${CLIMATE.rainyMonthMm} mm of rain; the wettest is ${wettest}.`;
  if (rainy.length === 12) return `Every month averages ${CLIMATE.rainyMonthMm} mm of rain or more; the driest is ${driest}.`;
  const runs = monthRuns(rainy)
    .sort((a, b) => runLength(b) - runLength(a))
    .map(([a, b]) => (a === b ? monthName(a) : `${monthName(a)}–${monthName(b)}`));
  const list = runs.length === 1 ? runs[0] : `${runs.slice(0, -1).join(', ')} and ${runs[runs.length - 1]}`;
  return `Rainy months (${CLIMATE.rainyMonthMm} mm or more): ${list}. Driest: ${driest}.`;
}

export interface PulseRow {
  point_id: string;
  curve: { day: number; p10: number; p50: number; p90: number }[];
  recent: { date: string; cms: number }[];
  forecast: { date: string; cms: number }[];
  latest_date: string;
  latest_cms: number;
  band: 'low' | 'usual' | 'high';
  trend_7d: 'rising' | 'falling' | 'steady';
  forecast_trend: 'rising' | 'falling' | 'steady' | null;
  this_week: string;
  years: number;
  as_of: string;
}

interface RiverSnapRow {
  point_id: string;
  ok: boolean;
}

const pulseRows = readJson<PulseRow[]>('marts/mart_entry_pulse.json', []);
const snapRows = readJson<RiverSnapRow[]>('marts/mart_entry_river_snap.json', []);

export function pulseFor(pointId: string | undefined): PulseRow | null {
  if (!snapRows.some((r) => r.point_id === pointId && r.ok)) return null;
  return pulseRows.find((r) => r.point_id === pointId) ?? null;
}

const MONTH_STARTS = [1, 32, 60, 91, 121, 152, 182, 213, 244, 274, 305, 335];

export function day365(iso: string): number {
  const d = new Date(iso);
  const month = d.getUTCMonth();
  return MONTH_STARTS[month] + Math.min(d.getUTCDate(), month === 1 ? 28 : 31) - 1;
}

export function dayName(day: number): string {
  const month = MONTH_STARTS.findLastIndex((start) => start <= day);
  const date = day - MONTH_STARTS[month] + 1;
  return `${date <= 10 ? 'early' : date <= 20 ? 'mid' : 'late'} ${MONTHS[month]}`;
}

export function riverPeakLine(row: PulseRow): string {
  const peak = row.curve.reduce((a, b) => (b.p50 > a.p50 ? b : a), row.curve[0]);
  const low = row.curve.reduce((a, b) => (b.p50 < a.p50 ? b : a), row.curve[0]);
  return `The river typically runs highest in ${dayName(peak.day)} and lowest in ${dayName(low.day)}.`;
}
