import { useLayoutEffect, useMemo, useRef, useState } from "react";
import { useQuery } from "@tanstack/react-query";
import DeckGL from "@deck.gl/react";
import { WebMercatorViewport } from "@deck.gl/core";
import { GeoJsonLayer, TextLayer } from "@deck.gl/layers";
import MapGL from "react-map-gl/maplibre";
import { MapPin } from "lucide-react";
import { apiFetch, formatCurrency } from "@/lib/utils";
import { COUNTRIES, useCountryStore } from "@/stores/useCountryStore";
import { DEFAULT_VIEW, MAP_STYLE } from "@/lib/basemap";

interface CoverageFeature {
  type: "Feature";
  geometry: { type: string; coordinates: number[][][] } | null;
  properties: {
    municipality: string;
    properties_count: number;
    min_value: number;
    median_value: number;
    max_value: number;
    roll_year: number | null;
    area_km2: number | null;
    centre: [number, number];
  };
}

interface CoverageResponse {
  type: "FeatureCollection";
  features: CoverageFeature[];
}

/** UK districts arrive lower-cased from the roll category; title-case them. */
const titleCase = (value: string) =>
  value.replace(/\w\S*/g, (w) => w[0].toUpperCase() + w.slice(1));

// Ordered by median value so the legend reads as a price ranking.
const FILLS: [number, number, number][] = [
  [16, 185, 129],
  [59, 130, 246],
  [168, 85, 247],
  [244, 114, 182],
];

/**
 * A view that contains the districts actually returned.
 *
 * This was `{ longitude: 20.9, latitude: -34.0, zoom: 6.3 }` — the Western
 * Cape — left behind when South Africa was removed. The page therefore opened
 * over South Africa and drew England and Wales somewhere off the top of the
 * screen, on the one page whose whole argument is that geography is the
 * model's strongest feature. Deriving it from the data cannot go stale the
 * same way: the next country added is framed correctly without anyone
 * remembering this line.
 *
 * `fitBounds` rather than a zoom computed from the latitude span, because the
 * container is wide and short (h-72) and a Mercator viewport shows fewer
 * degrees of latitude than of longitude at the same zoom. Solving for latitude
 * alone put Cornwall off the bottom of a map that listed it in the legend
 * directly underneath.
 */
function viewForFeatures(features: CoverageFeature[], width: number, height: number) {
  const fallback = { ...DEFAULT_VIEW, pitch: 0, bearing: 0 };
  const points: number[][] = features.flatMap((feature) =>
    feature.geometry ? feature.geometry.coordinates.flat() : [],
  );
  if (!points.length || width <= 0 || height <= 0) return fallback;

  const longitudes = points.map((point) => point[0]);
  const latitudes = points.map((point) => point[1]);
  const bounds: [[number, number], [number, number]] = [
    [Math.min(...longitudes), Math.min(...latitudes)],
    [Math.max(...longitudes), Math.max(...latitudes)],
  ];

  try {
    const { longitude, latitude, zoom } = new WebMercatorViewport({
      width,
      height,
    }).fitBounds(bounds, { padding: 12 });
    return { longitude, latitude, zoom: Math.min(zoom, 12), pitch: 0, bearing: 0 };
  } catch {
    // fitBounds throws on degenerate bounds — a single district whose hull
    // collapses to a point. The country view is a reasonable answer there.
    return fallback;
  }
}

/** The rendered size of the map container, so the view can be fitted to it. */
function useElementSize() {
  const ref = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ width: 0, height: 0 });

  useLayoutEffect(() => {
    const element = ref.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => {
      const { width, height } = entry.contentRect;
      setSize((current) =>
        current.width === width && current.height === height ? current : { width, height },
      );
    });
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  return [ref, size] as const;
}

export default function CoverageMap() {
  const regionLabel = useCountryStore((s) => COUNTRIES[s.country].regionLabel);
  // "municipality" + "s" produced "municipalitys". The store has carried the
  // correct plural since the UK was added; this line just never read it.
  const regionLabelPlural = useCountryStore((s) => COUNTRIES[s.country].regionLabelPlural);
  const countryName = useCountryStore((s) => COUNTRIES[s.country].name);
  const { data, isLoading } = useQuery<CoverageResponse>({
    queryKey: ["map-coverage"],
    queryFn: () => apiFetch("/map/coverage"),
    staleTime: 5 * 60_000,
  });

  const ranked = useMemo(
    () =>
      [...(data?.features ?? [])].sort(
        (a, b) => b.properties.median_value - a.properties.median_value,
      ),
    [data],
  );

  const [mapRef, mapSize] = useElementSize();
  const initialView = useMemo(
    () => viewForFeatures(data?.features ?? [], mapSize.width, mapSize.height),
    [data, mapSize.width, mapSize.height],
  );

  const colourFor = useMemo(() => {
    const map = new globalThis.Map<string, [number, number, number]>();
    ranked.forEach((f, i) => map.set(f.properties.municipality, FILLS[i % FILLS.length]));
    return map;
  }, [ranked]);

  const layers = useMemo(() => {
    if (!data) return [];
    return [
      new GeoJsonLayer({
        id: "coverage-hulls",
        // deck.gl types the accessor against generic GeoJSON, so the narrower
        // CoverageFeature is cast at the boundary rather than throughout.
        data: data as never,
        filled: true,
        stroked: true,
        getFillColor: ((f: CoverageFeature) => {
          const c = colourFor.get(f.properties.municipality) ?? [100, 116, 139];
          return [...c, 90];
        }) as never,
        getLineColor: ((f: CoverageFeature) => {
          const c = colourFor.get(f.properties.municipality) ?? [100, 116, 139];
          return [...c, 220];
        }) as never,
        lineWidthMinPixels: 1.5,
        pickable: true,
      }),
      new TextLayer({
        id: "coverage-labels",
        data: data.features,
        getPosition: ((f: CoverageFeature) => f.properties.centre) as never,
        getText: ((f: CoverageFeature) =>
          titleCase(f.properties.municipality)) as never,
        getSize: 11,
        getColor: [226, 232, 240, 230],
        getPixelOffset: [0, -10],
        fontFamily: "system-ui, sans-serif",
      }),
    ];
  }, [data, colourFor]);

  return (
    <div className="glass-panel p-5">
      <h2 className="text-sm font-semibold text-white flex items-center gap-2 mb-1">
        <MapPin className="w-4 h-4 text-brand-400" /> Where the data comes from
      </h2>
      <p className="text-xs text-surface-400 mb-4">
        {ranked.length}{" "}
        {(ranked.length === 1 ? regionLabel : regionLabelPlural).toLowerCase()} in {countryName}.
        Each shape is the footprint of the
        properties actually held — a concave hull of the source data, <strong>not</strong> an
        official administrative boundary. Median values differ several-fold across them, which is
        why {regionLabel.toLowerCase()} is one of the model&apos;s strongest features.
      </p>

      <div
        ref={mapRef}
        className="relative h-72 rounded-lg overflow-hidden border border-surface-800"
      >
        {isLoading ? (
          <div className="h-full w-full animate-pulse bg-surface-800/60" />
        ) : (
          <DeckGL
            // initialViewState is read on mount only, and the fitted view is not
            // known until the container has been measured and the data has
            // arrived. Keying on it remounts the map once, when both are in.
            key={`${initialView.longitude.toFixed(3)},${initialView.latitude.toFixed(3)},${initialView.zoom.toFixed(2)}`}
            initialViewState={initialView}
            controller={true}
            layers={layers}
            getTooltip={({ object }) => {
              const f = object as CoverageFeature | null;
              if (!f?.properties) return null;
              const p = f.properties;
              return {
                text: [
                  titleCase(p.municipality),
                  `${p.properties_count.toLocaleString()} properties`,
                  `median ${formatCurrency(p.median_value)}`,
                  `${p.area_km2?.toLocaleString()} km² · roll ${p.roll_year}`,
                ].join("\n"),
              };
            }}
          >
            <MapGL reuseMaps mapStyle={MAP_STYLE} attributionControl={true} />
          </DeckGL>
        )}
      </div>

      <div className="mt-4 space-y-2">
        {ranked.map((f) => {
          const p = f.properties;
          const c = colourFor.get(p.municipality) ?? [100, 116, 139];
          return (
            <div key={p.municipality} className="flex items-center gap-3 text-xs">
              <span
                className="h-2.5 w-2.5 shrink-0 rounded-sm"
                style={{ backgroundColor: `rgb(${c[0]},${c[1]},${c[2]})` }}
              />
              <span className="w-32 shrink-0 text-surface-200">
                {titleCase(p.municipality)}
              </span>
              <span className="w-24 text-right font-mono text-white">
                {formatCurrency(p.median_value)}
              </span>
              <span className="w-20 text-right font-mono text-surface-400">
                {p.properties_count.toLocaleString()}
              </span>
              <span className="w-20 text-right font-mono text-surface-500">
                {p.area_km2?.toLocaleString()} km²
              </span>
              <span className="w-16 text-right font-mono text-surface-500">{p.roll_year}</span>
            </div>
          );
        })}
        <div className="flex items-center gap-3 border-t border-surface-800 pt-2 text-[10px] uppercase tracking-wide text-surface-500">
          <span className="h-2.5 w-2.5 shrink-0" />
          <span className="w-32 shrink-0">{regionLabel.toLowerCase()}</span>
          <span className="w-24 text-right">median value</span>
          <span className="w-20 text-right">properties</span>
          <span className="w-20 text-right">extent</span>
          <span className="w-16 text-right">roll year</span>
        </div>
      </div>
    </div>
  );
}
