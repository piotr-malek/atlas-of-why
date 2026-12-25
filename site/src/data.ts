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
  photo_only?: boolean;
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

export interface WaterMonths {
  years: [number, number];
  bounds: [number, number, number, number];
  all_year_share: number;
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

const CLOUDY = 0.1;
const MIN_SWING = 0.05;

function extremes(water: WaterMonths) {
  const clear = water.months.filter((m) => m.hidden_share < CLOUDY);
  if (!clear.length) return null;
  const most = clear.reduce((a, b) => (b.water_share > a.water_share ? b : a));
  const least = clear.reduce((a, b) => (b.water_share + b.hidden_share < a.water_share + a.hidden_share ? b : a));
  return most.water_share - least.water_share - least.hidden_share >= MIN_SWING ? { most, least } : null;
}

/** The water map is only worth showing where water comes and goes: the sea or a steady lake gives twelve equal months. */
export const hasSeasons = (water: WaterMonths) => extremes(water) !== null;

export function waterLine(water: WaterMonths): string {
  const pct = (v: number) => `${Math.round(v * 100)}%`;
  const allYear = water.all_year_share;
  const lines = [
    allYear >= 0.01
      ? `About ${pct(allYear)} of this 5 km square is under water all year.`
      : 'Almost none of this 5 km square is under water all year.',
  ];
  const range = extremes(water);
  if (range) {
    const { most, least } = range;
    lines.push(
      `Water covers the least in ${monthName(least.month, 'long')} (${pct(least.water_share)}) and the most in ${monthName(most.month, 'long')} (${pct(most.water_share)}).`,
    );
  }
  const cloudy = water.months.filter((m) => m.hidden_share >= CLOUDY);
  if (cloudy.length) {
    const names = monthRuns(cloudy.map((m) => m.month)).flatMap((run) =>
      runLength(run) > 2 ? [`${monthName(run[0], 'long')} to ${monthName(run[1], 'long')}`] : [...new Set(run)].map((m) => monthName(m, 'long')),
    );
    const list = names.length === 1 ? names[0] : `${names.slice(0, -1).join(', ')} and ${names[names.length - 1]}`;
    lines.push(`Clouds often block the view in ${list}, so there may be more water then than the map shows.`);
  }
  return lines.join(' ');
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
