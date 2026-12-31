import maplibreCss from 'maplibre-gl/dist/maplibre-gl.css?url';
import maplibreWorker from 'maplibre-gl/dist/maplibre-gl-worker.mjs?url';
import type { Map as MapLibre } from 'maplibre-gl';

export async function loadMaplibre() {
  const css = document.createElement('link');
  css.rel = 'stylesheet';
  css.href = maplibreCss;
  document.head.append(css);
  const maplibregl = await import('maplibre-gl');
  maplibregl.setWorkerUrl(maplibreWorker); // maplibre 6 loads its worker from a file beside its bundle, which Vite does not copy
  return maplibregl;
}

const FILLS: Record<string, string> = { park: '#e3ebe0', landcover_wood: '#dfe8dc', landuse_residential: '#ebebe4' };

/** The site's colours on the pale OpenFreeMap style, and place names in Latin letters only. */
export function tint(map: MapLibre) {
  map.setPaintProperty('background', 'background-color', '#f5f6f1');
  map.setPaintProperty('water', 'fill-color', '#c5dedb');
  map.setPaintProperty('waterway', 'line-color', '#a9cdc9');
  for (const [id, colour] of Object.entries(FILLS)) if (map.getLayer(id)) map.setPaintProperty(id, 'fill-color', colour);
  for (const layer of map.getStyle().layers) {
    if (layer.type !== 'symbol' || !/^(label_|water_name|waterway_line)/.test(layer.id)) continue;
    map.setLayoutProperty(layer.id, 'text-field', ['coalesce', ['get', 'name:en'], ['get', 'name:latin'], ['get', 'name']]);
    map.setPaintProperty(layer.id, 'text-color', layer.id.startsWith('label_') ? '#55645f' : '#4b7f79');
  }
}

export function foldAttribution(container: HTMLElement) {
  const attrib = container.querySelector('.maplibregl-ctrl-attrib');
  attrib?.classList.remove('maplibregl-compact-show');
  attrib?.removeAttribute('open');
}
