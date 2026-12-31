import { existsSync, readFileSync } from 'node:fs';
import { join, resolve } from 'node:path';

const DATA_BRANCH = resolve(process.env.ATLAS_DATA_BRANCH ?? '../data/databranch');

function readJson<T>(relative: string, fallback: T): T {
  const path = join(DATA_BRANCH, relative);
  return existsSync(path) ? (JSON.parse(readFileSync(path, 'utf-8')) as T) : fallback;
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

export function climateFor(pointId: string | undefined): ClimateRow | null {
  return climateRows.find((r) => r.point_id === pointId) ?? null;
}

const MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December'];

export const monthName = (month: number, style: 'short' | 'long' = 'short') =>
  style === 'long' ? MONTHS[month - 1] : MONTHS[month - 1].slice(0, 3);

/** Rain in the last 90 days against the same dates in 1991–2020. */
export function latelyLine(row: ClimateRow): string | null {
  if (row.recent_pct_of_normal === null || !row.data_end) return null;
  const off = Math.round((row.recent_pct_of_normal - 1) * 100);
  const end = new Date(row.data_end).toLocaleDateString('en-GB', { day: 'numeric', month: 'long', timeZone: 'UTC' });
  const said = Math.abs(off) < 10 ? 'about as much rain as usual' : `${Math.abs(off)}% ${off > 0 ? 'more' : 'less'} rain than usual`;
  return `The 90 days to ${end} brought ${said}.`;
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
