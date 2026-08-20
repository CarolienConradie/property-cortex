import { useCallback, useEffect, useMemo, useState } from "react";
import { useCountryStore } from "@/stores/useCountryStore";
import DeckGL from "@deck.gl/react";
import { ScatterplotLayer, GeoJsonLayer } from "@deck.gl/layers";
import { HeatmapLayer } from "@deck.gl/aggregation-layers";
import { Map, NavigationControl } from "react-map-gl/maplibre";
import type { PickingInfo, ViewStateChangeParameters } from "@deck.gl/core";
import type { StyleSpecification } from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";
import { amenityRgb } from "@/lib/amenities";

export const MAP_STYLE: StyleSpecification = {
  version: 8,
  sources: {
    carto: {
      type: "raster" as const,
      tiles: [
        "https://basemaps.cartocdn.com/light_all/{z}/{x}/{y}.png",
        "https://basemaps.cartocdn.com/light_all/{z}/{x}/{y}@2x.png",
      ],
      tileSize: 256,
      attribution: "&copy; OpenStreetMap contributors &copy; CARTO",
    },
  },
  layers: [
    {
      id: "carto",
      type: "raster" as const,
      source: "carto",
    },
  ],
};

// One opening view per country, wide enough to hold every region we carry.
// A single hardcoded view left the UK looking empty: the map opened over the
// Western Cape and no British property was ever in frame.
export const COUNTRY_VIEWS: Record<string, { longitude: number; latitude: number; zoom: number }> = {
  // Between Theewaterskloof and Mossel Bay, spanning all four municipalities.
  ZA: { longitude: 20.6, latitude: -33.9, zoom: 7.0 },
  // Wide enough for Cornwall in the south-west up to Hull and Blackpool.
  GB: { longitude: -2.6, latitude: 52.4, zoom: 5.6 },
};

const INITIAL_VIEW_STATE = {
  ...COUNTRY_VIEWS.ZA,
  pitch: 0,
  bearing: 0,
};

const PROPERTY_COLORS: Record<string, [number, number, number]> = {
  house: [59, 130, 246],
  apartment: [16, 185, 129],
  townhouse: [245, 158, 11],
  commercial: [139, 92, 246],
};

function getPropertyColor(type: string | null): [number, number, number] {
  return PROPERTY_COLORS[type?.toLowerCase() ?? ""] ?? [148, 163, 184];
}

interface MapViewProps {
  activeLayer: string;
  properties?: GeoJSON.FeatureCollection;
  amenities?: GeoJSON.FeatureCollection;
  suburbBoundaries?: GeoJSON.FeatureCollection;
  crime?: GeoJSON.FeatureCollection;
  transport?: GeoJSON.FeatureCollection;
  flood?: GeoJSON.FeatureCollection;
  fire?: GeoJSON.FeatureCollection;
  onViewStateChange: (bounds: {
    sw_lat: number;
    sw_lng: number;
    ne_lat: number;
    ne_lng: number;
  }) => void;
  onZoomChange: (zoom: number) => void;
}

export default function MapView({
  activeLayer,
  properties,
  amenities,
  suburbBoundaries,
  crime,
  transport,
  flood,
  fire,
  onViewStateChange,
  onZoomChange,
}: MapViewProps) {
  const country = useCountryStore((s) => s.country);
  const [viewState, setViewState] = useState({
    ...INITIAL_VIEW_STATE,
    ...(COUNTRY_VIEWS[country] ?? COUNTRY_VIEWS.ZA),
  });

  // Bounds for a view state. There is deliberately no minimum-zoom gate: the
  // default view is regional (zoom 7.5) so that all four municipalities are
  // visible at once, and gating above that left the map permanently empty. The
  // /map/properties endpoint caps its result set below zoom 14, so a wide view
  // is cheap.
  const boundsFor = useCallback((vs: { longitude?: number; latitude?: number; zoom?: number }) => {
    const zoom = vs.zoom ?? 10;
    if (vs.longitude == null || vs.latitude == null) return null;
    const latDiff = 360 / Math.pow(2, zoom);
    const lngDiff = latDiff / Math.cos((vs.latitude * Math.PI) / 180);
    return {
      sw_lat: vs.latitude - latDiff / 2,
      sw_lng: vs.longitude - lngDiff / 2,
      ne_lat: vs.latitude + latDiff / 2,
      ne_lng: vs.longitude + lngDiff / 2,
    };
  }, []);

  // Emit bounds once on mount. Without this the first data load waited for the
  // user to pan or zoom, so the map opened empty every time.
  // Re-frames whenever the country changes, so switching markets moves the map
  // to that country rather than leaving the viewer over an empty ocean.
  useEffect(() => {
    const view = { ...INITIAL_VIEW_STATE, ...(COUNTRY_VIEWS[country] ?? COUNTRY_VIEWS.ZA) };
    setViewState(view);
    const bounds = boundsFor(view);
    if (bounds) onViewStateChange(bounds);
    onZoomChange(Math.round(view.zoom));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [country]);

  const handleViewStateChange = useCallback(
    ({ viewState: vs }: ViewStateChangeParameters) => {
      setViewState(vs);
      onZoomChange(Math.round(vs.zoom ?? 10));
      const next = boundsFor(vs);
      if (next) onViewStateChange(next);
    },
    [boundsFor, onViewStateChange, onZoomChange],
  );

  const propertyLayer = useMemo(
    () =>
      properties?.features.length
        ? new ScatterplotLayer({
            id: "properties",
            data: properties.features,
            getPosition: (d) => {
              const geom = (d as GeoJSON.Feature).geometry as GeoJSON.Point;
              return geom.coordinates as [number, number];
            },
            getFillColor: (d) =>
              getPropertyColor((d as GeoJSON.Feature).properties?.type as string | null),
            getRadius: 6,
            radiusMinPixels: 3,
            radiusMaxPixels: 12,
            pickable: true,
            opacity: 0.8,
            stroked: true,
            getLineColor: (d) => {
              const p = (d as GeoJSON.Feature).properties as {
                location_accuracy?: string | null;
              };
              return p.location_accuracy === "suburb"
                ? [245, 158, 11, 220]
                : [255, 255, 255, 0];
            },
            getLineWidth: (d) => {
              const p = (d as GeoJSON.Feature).properties as {
                location_accuracy?: string | null;
              };
              return p.location_accuracy === "suburb" ? 2 : 0.5;
            },
            lineWidthUnits: "pixels",
          })
        : null,
    [properties],
  );

  const heatmapLayer = useMemo(
    () =>
      properties?.features.length
        ? new HeatmapLayer({
            id: "price-heatmap",
            data: properties.features,
            getPosition: (d) => {
              const geom = (d as GeoJSON.Feature).geometry as GeoJSON.Point;
              return geom.coordinates as [number, number];
            },
            getWeight: (d) => {
              const p = (d as GeoJSON.Feature).properties as {
                erf_size?: number;
                floor_area?: number;
              };
              return p.erf_size ?? p.floor_area ?? 1;
            },
            radiusPixels: 30,
            intensity: 1,
            threshold: 0.05,
            colorRange: [
              [0, 128, 255],
              [0, 200, 200],
              [0, 255, 128],
              [200, 255, 0],
              [255, 128, 0],
              [255, 0, 0],
            ] as [number, number, number][],
          })
        : null,
    [properties],
  );

  const amenityLayer = useMemo(() => {
    if (!amenities?.features.length) return null;
    return new ScatterplotLayer({
      id: "amenities",
      data: amenities.features,
      getPosition: (d) => {
        const geom = (d as GeoJSON.Feature).geometry as GeoJSON.Point;
        return geom.coordinates as [number, number];
      },
      getFillColor: (d) => {
        const category = (d as GeoJSON.Feature).properties?.category as string | undefined;
        return amenityRgb(category);
      },
      getRadius: 5,
      radiusMinPixels: 3,
      radiusMaxPixels: 9,
      pickable: true,
      stroked: true,
      getLineColor: [15, 23, 42, 180],
      lineWidthMinPixels: 0.5,
      opacity: 0.9,
    });
  }, [amenities]);

  const suburbLayer = useMemo(
    () =>
      suburbBoundaries?.features.length
        ? new GeoJsonLayer({
            id: "suburb-boundaries",
            data: suburbBoundaries,
            filled: false,
            stroked: true,
            getLineColor: [148, 163, 184, 150],
            getLineWidth: 2,
            lineWidthMinPixels: 1,
            pickable: true,
          })
        : null,
    [suburbBoundaries],
  );

  const crimeLayer = useMemo(() => {
    if (!crime?.features.length) return null;
    const colorFor = (total: number): [number, number, number] => {
      if (total >= 400) return [239, 68, 68];
      if (total >= 200) return [249, 115, 22];
      if (total >= 100) return [250, 204, 21];
      if (total >= 40) return [34, 197, 94];
      return [59, 130, 246];
    };
    return new GeoJsonLayer({
      id: "crime",
      data: crime,
      filled: true,
      stroked: true,
      getFillColor: (d) => {
        const total = (d as GeoJSON.Feature).properties?.total as number | undefined;
        return [...colorFor(total ?? 0), 90] as [number, number, number, number];
      },
      getLineColor: [255, 255, 255, 160],
      getLineWidth: 1,
      lineWidthMinPixels: 1,
      pickable: true,
    });
  }, [crime]);

  const transportLayer = useMemo(() => {
    if (!transport?.features.length) return null;
    const stopColors: Record<string, [number, number, number]> = {
      bus: [59, 130, 246],
      train: [168, 85, 247],
      minibus: [250, 204, 21],
      taxi: [16, 185, 129],
    };
    return new ScatterplotLayer({
      id: "transport",
      data: transport.features,
      getPosition: (d) => {
        const geom = (d as GeoJSON.Feature).geometry as GeoJSON.Point;
        return geom.coordinates as [number, number];
      },
      getFillColor: (d) => {
        const type = (d as GeoJSON.Feature).properties?.type as string | undefined;
        return stopColors[type?.toLowerCase() ?? ""] ?? [148, 163, 184];
      },
      getRadius: 6,
      radiusMinPixels: 4,
      radiusMaxPixels: 10,
      pickable: true,
      stroked: true,
      getLineColor: [255, 255, 255, 220],
      getLineWidth: 1,
      opacity: 0.85,
    });
  }, [transport]);

  const floodLayer = useMemo(() => {
    if (!flood?.features.length) return null;
    return new GeoJsonLayer({
      id: "flood",
      data: flood,
      filled: true,
      stroked: true,
      getFillColor: (d) => {
        const type = (d as GeoJSON.Feature).properties?.type as string | undefined;
        return type === "waterbody" ? [59, 130, 246, 70] : [59, 130, 246, 25];
      },
      getLineColor: (d) => {
        const type = (d as GeoJSON.Feature).properties?.type as string | undefined;
        return type === "watercourse" ? [96, 165, 250, 200] : [37, 99, 235, 160];
      },
      getLineWidth: (d) => {
        const type = (d as GeoJSON.Feature).properties?.type as string | undefined;
        return type === "watercourse" ? 2 : 1;
      },
      lineWidthUnits: "pixels",
      lineWidthMinPixels: 1,
      pickable: true,
    });
  }, [flood]);

  const fireLayer = useMemo(() => {
    if (!fire?.features.length) return null;
    const fill: Record<string, [number, number, number, number]> = {
      high: [239, 68, 68, 90],
      medium: [249, 115, 22, 75],
      low: [250, 204, 21, 60],
    };
    const line: Record<string, [number, number, number]> = {
      high: [239, 68, 68],
      medium: [249, 115, 22],
      low: [202, 138, 4],
    };
    return new GeoJsonLayer({
      id: "fire",
      data: fire,
      filled: true,
      stroked: true,
      getFillColor: (d) => {
        const risk = (d as GeoJSON.Feature).properties?.risk_level as string | undefined;
        return fill[risk ?? "medium"] ?? fill.medium;
      },
      getLineColor: (d) => {
        const risk = (d as GeoJSON.Feature).properties?.risk_level as string | undefined;
        return line[risk ?? "medium"] ?? line.medium;
      },
      lineWidthUnits: "pixels",
      lineWidthMinPixels: 1,
      pickable: true,
    });
  }, [fire]);

  const layers = useMemo(() => {
    const result = [];

    if (activeLayer === "properties" && propertyLayer) result.push(propertyLayer);
    else if (activeLayer === "heatmap" && heatmapLayer) result.push(heatmapLayer);
    else if (activeLayer === "amenities" && amenityLayer) result.push(amenityLayer);
    else if (activeLayer === "crime" && crimeLayer) result.push(crimeLayer);
    else if (activeLayer === "transport" && transportLayer) result.push(transportLayer);
    else if (activeLayer === "flood" && floodLayer) result.push(floodLayer);
    else if (activeLayer === "fire" && fireLayer) result.push(fireLayer);

    if (suburbLayer && (activeLayer === "properties" || activeLayer === "heatmap")) {
      result.push(suburbLayer);
    }

    return result;
  }, [activeLayer, propertyLayer, heatmapLayer, amenityLayer, suburbLayer, crimeLayer, transportLayer, floodLayer, fireLayer]);

  const getTooltip = ({ object, layer }: PickingInfo) => {
    if (!object) return null;
    const p = (object as GeoJSON.Feature).properties as Record<string, unknown> | null;
    if (!p) return null;

    const esc = (v: unknown) =>
      String(v ?? "")
        .replace(/&/g, "&amp;")
        .replace(/</g, "&lt;")
        .replace(/>/g, "&gt;")
        .replace(/"/g, "&quot;");

    // deck.gl renders a bare string return as plain text. Return { html, style }
    // so the markup renders, on a dark panel that the white tooltip text needs.
    const tip = (html: string) => ({
      html,
      style: {
        backgroundColor: "#0f172a",
        border: "1px solid rgba(148,163,184,0.25)",
        borderRadius: "10px",
        boxShadow: "0 8px 24px rgba(0,0,0,0.45)",
        color: "#e2e8f0",
        fontSize: "12px",
        pointerEvents: "none",
      },
    });

    if (layer?.id === "suburb-boundaries") {
      return tip(
        `<div style="padding:8px 12px;font-size:12px;color:#fff;"><strong>${esc(
          p.name,
        )}</strong></div>`,
      );
    }

    if (layer?.id === "crime") {
      return tip(`<div style="padding:8px 12px;font-size:12px;min-width:150px;">
        <div style="font-weight:600;color:#fff;">${esc(p.name)}</div>
        <div style="color:#94a3b8;margin-top:2px;">Incidents (${esc(p.year) || "latest"}): ${esc(
        Number(p.total).toLocaleString(),
      )}</div>
      </div>`);
    }

    if (layer?.id === "transport") {
      return tip(`<div style="padding:8px 12px;font-size:12px;min-width:140px;">
        <div style="font-weight:600;color:#fff;text-transform:capitalize;">${esc(p.type)}</div>
        <div style="color:#94a3b8;margin-top:2px;">${esc(p.name) || "Transport stop"}</div>
      </div>`);
    }

    if (layer?.id === "flood") {
      const label = p.name || p.description;
      return tip(`<div style="padding:8px 12px;font-size:12px;min-width:140px;">
        <div style="font-weight:600;color:#fff;text-transform:capitalize;">${esc(
          p.type,
        )}</div>
        <div style="color:#94a3b8;margin-top:2px;">${esc(label) || "Flood-prone water feature"}</div>
      </div>`);
    }

    if (layer?.id === "fire") {
      const riskColors: Record<string, string> = {
        high: "#ef4444",
        medium: "#f97316",
        low: "#eab308",
      };
      const risk = String(p.risk_level ?? "medium");
      return tip(`<div style="padding:8px 12px;font-size:12px;min-width:160px;">
        <div style="font-weight:600;color:#fff;">${esc(p.name) || "Wildland vegetation"}</div>
        <div style="margin-top:2px;text-transform:capitalize;color:${riskColors[risk] ?? "#f97316"};">
          ${esc(risk)} fire risk</div>
        <div style="color:#94a3b8;text-transform:capitalize;">${esc(p.veg_type)}</div>
      </div>`);
    }

    if (activeLayer === "amenities") {
      const category = p.category
        ? `<div style="color:#94a3b8;text-transform:capitalize;">${esc(p.category)}</div>`
        : "";
      return tip(`<div style="padding:8px 12px;font-size:12px;min-width:140px;">
        <div style="font-weight:600;color:#fff;text-transform:capitalize;">${esc(p.name)}</div>
        <div style="color:#94a3b8;text-transform:capitalize;">${esc(p.type)}</div>
        ${category}
      </div>`);
    }

    const rows: string[] = [];
    if ((p.bedrooms as number) != null)
      rows.push(`<div>Bedrooms: ${esc(p.bedrooms)}</div>`);
    if ((p.bathrooms as number) != null)
      rows.push(`<div>Bathrooms: ${esc(p.bathrooms)}</div>`);
    if ((p.erf_size as number) != null)
      rows.push(`<div>Erf: ${Number(p.erf_size).toLocaleString()} m&sup2;</div>`);
    if ((p.floor_area as number) != null)
      rows.push(`<div>Floor: ${Number(p.floor_area).toLocaleString()} m&sup2;</div>`);
    if (p.location_accuracy === "suburb")
      rows.push(`<div style="color:#f59e0b;margin-top:2px;">Estimated location (suburb centroid)</div>`);

    return tip(`<div style="padding:8px 12px;font-size:12px;min-width:150px;">
      <div style="font-weight:600;color:#fff;text-transform:capitalize;">${esc(p.type)}</div>
      <div style="color:#94a3b8;margin-top:2px;">${rows.join("")}</div>
    </div>`);
  };

  return (
    <DeckGL
      viewState={viewState}
      onViewStateChange={handleViewStateChange}
      controller={{ doubleClickZoom: false, scrollZoom: true }}
      layers={layers}
      getTooltip={getTooltip}
    >
      <Map
        mapStyle={MAP_STYLE}
        attributionControl={true}
        reuseMaps
      >
        <NavigationControl position="top-right" />
      </Map>
    </DeckGL>
  );
}
