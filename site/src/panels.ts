import PANELS from './panels.json';

interface Placed {
  after: [string, number];
  title: string;
  text: string;
}

export interface View extends Placed {
  kind: 'view';
  file: string;
  scene: string;
  lat: number;
  lon: number;
  km: [number, number];
  alt: string;
  also?: string;
  labels: { name: string; lat: number; lon: number }[];
}

export type Panel = View | (Placed & { kind: 'rain' | 'river' | 'water' });

export const panelsFor = (story: string): Panel[] => (PANELS as unknown as Record<string, Panel[]>)[story] ?? [];
