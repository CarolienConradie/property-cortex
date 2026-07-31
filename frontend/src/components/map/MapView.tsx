import { useCallback, useMemo, useState } from "react";
import DeckGL from "@deck.gl/react";
import { ScatterplotLayer, GeoJsonLayer } from "@deck.gl/layers";
import { HeatmapLayer } from "@deck.gl/aggregation-layers";
import { Map, NavigationControl, Popup } from "react-map-gl";
import type { PickingInfo, ViewStateChangeParameters } from "@deck.gl/core";
import maplibregl from "maplibre-gl";
import "maplibre-gl/dist/maplibre-gl.css";

const MAP_STYLE = {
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

const INITIAL_VIEW_STATE = {
  longitude: 18.4241,
  latitude: -33.9249,
  zoom: 10,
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
  onViewStateChange,
  onZoomChange,
}: MapViewProps) {
  const [viewState, setViewState] = useState(INITIAL_VIEW_STATE);
  const [hoveredItem, setHoveredItem] = useState<PickingInfo | null>(null);

  const handleViewStateChange = useCallback(
    ({ viewState: vs }: ViewStateChangeParameters) => {
      setViewState(vs);
      const zoom = vs.zoom ?? 10;
      onZoomChange(Math.round(zoom));

      if (zoom > 8 && vs.longitude != null && vs.latitude != null) {
        const latDiff = 360 / Math.pow(2, zoom);
        const lngDiff = latDiff / Math.cos((vs.latitude * Math.PI) / 180);
        onViewStateChange({
          sw_lat: vs.latitude - latDiff / 2,
          sw_lng: vs.longitude - lngDiff / 2,
          ne_lat: vs.latitude + latDiff / 2,
          ne_lng: vs.longitude + lngDiff / 2,
        });
      }
    },
    [onViewStateChange, onZoomChange],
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
            onHover: setHoveredItem,
            opacity: 0.8,
            stroked: false,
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
    const amenityColors: Record<string, [number, number, number]> = {
      school: [99, 102, 241],
      hospital: [239, 68, 68],
      park: [34, 197, 94],
      transport: [250, 204, 21],
      shopping: [168, 85, 247],
    };
    return new ScatterplotLayer({
      id: "amenities",
      data: amenities.features,
      getPosition: (d) => {
        const geom = (d as GeoJSON.Feature).geometry as GeoJSON.Point;
        return geom.coordinates as [number, number];
      },
      getFillColor: (d) => {
        const type = (d as GeoJSON.Feature).properties?.type as string | undefined;
        return amenityColors[type?.toLowerCase() ?? ""] ?? [148, 163, 184];
      },
      getRadius: 5,
      radiusMinPixels: 4,
      radiusMaxPixels: 10,
      pickable: true,
      onHover: setHoveredItem,
      opacity: 0.7,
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
            onHover: setHoveredItem,
          })
        : null,
    [suburbBoundaries],
  );

  const layers = useMemo(() => {
    const result = [];

    if (activeLayer === "properties" && propertyLayer) result.push(propertyLayer);
    else if (activeLayer === "heatmap" && heatmapLayer) result.push(heatmapLayer);
    else if (activeLayer === "amenities" && amenityLayer) result.push(amenityLayer);

    if (suburbLayer && (activeLayer === "properties" || activeLayer === "heatmap")) {
      result.push(suburbLayer);
    }

    return result;
  }, [activeLayer, propertyLayer, heatmapLayer, amenityLayer, suburbLayer]);

  const popupContent = hoveredItem?.object?.properties ? (
    <div className="px-3 py-2 text-sm min-w-[180px]">
      {activeLayer === "amenities" ? (
        <>
          <p className="font-semibold text-white">
            {hoveredItem.object.properties.name as string}
          </p>
          <p className="text-surface-400 text-xs capitalize">
            {hoveredItem.object.properties.type as string}
          </p>
          <p className="text-surface-400 text-xs capitalize">
            {hoveredItem.object.properties.category as string}
          </p>
        </>
      ) : (
        <>
          <p className="font-semibold text-white capitalize">
            {hoveredItem.object.properties.type as string}
          </p>
          <div className="text-surface-400 text-xs space-y-0.5 mt-1">
            {(hoveredItem.object.properties.bedrooms as number) != null && (
              <p>Bedrooms: {hoveredItem.object.properties.bedrooms as number}</p>
            )}
            {(hoveredItem.object.properties.bathrooms as number) != null && (
              <p>Bathrooms: {hoveredItem.object.properties.bathrooms as number}</p>
            )}
            {(hoveredItem.object.properties.erf_size as number) != null && (
              <p>Erf: {Number(hoveredItem.object.properties.erf_size).toLocaleString()} m&sup2;</p>
            )}
            {(hoveredItem.object.properties.floor_area as number) != null && (
              <p>Floor: {Number(hoveredItem.object.properties.floor_area).toLocaleString()} m&sup2;</p>
            )}
          </div>
        </>
      )}
    </div>
  ) : null;

  return (
    <DeckGL
      viewState={viewState}
      onViewStateChange={handleViewStateChange}
      controller={{ doubleClickZoom: false, scrollZoom: true }}
      layers={layers}
      getTooltip={null}
    >
      <Map
        mapLib={maplibregl as never}
        mapStyle={MAP_STYLE}
        attributionControl={true}
        reuseMaps
      >
        <NavigationControl position="top-right" />
        {hoveredItem?.coordinate && popupContent && (
          <Popup
            longitude={hoveredItem.coordinate[0]}
            latitude={hoveredItem.coordinate[1]}
            onClose={() => setHoveredItem(null)}
            closeButton={true}
            closeOnClick={false}
            anchor="bottom"
            offset={10}
          >
            {popupContent}
          </Popup>
        )}
      </Map>
    </DeckGL>
  );
}
