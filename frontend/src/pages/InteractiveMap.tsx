import { useState, useCallback } from "react";
import { useQuery } from "@tanstack/react-query";
import { Layers, Filter, MapPin } from "lucide-react";
import MapView from "@/components/map/MapView";
import { fetchProperties, fetchAmenities } from "@/lib/map";
import type { ViewportBounds, MapFilters } from "@/types/map";
import { AMENITY_CATEGORIES, rgbCss } from "@/lib/amenities";

const LAYERS = [
  { id: "properties", label: "Properties" },
  { id: "heatmap", label: "Price Heatmap" },
  // Amenities, crime, transport, flood and fire layers were removed with the
  // synthetic seed data. Their pipelines exist but have not been run against
  // Oudtshoorn or Theewaterskloof, so offering the toggles would be a dead control.
];

export default function InteractiveMap() {
  const [activeLayer, setActiveLayer] = useState("properties");
  const [bounds, setBounds] = useState<ViewportBounds | null>(null);
  const [zoom, setZoom] = useState(10);
  const [filters, setFilters] = useState<MapFilters>({
    propertyType: null,
    minPrice: null,
    maxPrice: null,
    amenityType: null,
    amenityCategory: null,
  });

  // deck.gl emits a viewState change on every render frame, including inertia
  // and sub-pixel drift. Feeding those bounds straight into the React Query key
  // meant each one produced a fresh key and a fresh request, so the map never
  // stopped loading: fetch -> render -> nudge -> fetch. Rounding to ~100m and
  // discarding no-op updates lets the viewport settle.
  const handleViewStateChange = useCallback((newBounds: ViewportBounds) => {
    const round = (v: number) => Math.round(v * 1000) / 1000;
    const next: ViewportBounds = {
      sw_lat: round(newBounds.sw_lat),
      sw_lng: round(newBounds.sw_lng),
      ne_lat: round(newBounds.ne_lat),
      ne_lng: round(newBounds.ne_lng),
    };
    setBounds((prev) =>
      prev &&
      prev.sw_lat === next.sw_lat &&
      prev.sw_lng === next.sw_lng &&
      prev.ne_lat === next.ne_lat &&
      prev.ne_lng === next.ne_lng
        ? prev
        : next,
    );
  }, []);

  const propertiesQuery = useQuery({
    queryKey: ["map-properties", bounds, zoom, filters.propertyType, filters.minPrice, filters.maxPrice],
    queryFn: () => fetchProperties(bounds!, zoom, filters),
    enabled: !!bounds && (activeLayer === "properties" || activeLayer === "heatmap"),
    staleTime: 30_000,
  });

  const amenitiesQuery = useQuery({
    queryKey: ["map-amenities", bounds, filters.amenityType, filters.amenityCategory],
    queryFn: () => fetchAmenities(bounds!, filters),
    enabled: !!bounds && activeLayer === "amenities",
    staleTime: 30_000,
  });

  return (
    <div className="h-full flex flex-col lg:flex-row animate-fade-in">
      <div className="flex-1 relative bg-surface-900 rounded-xl overflow-hidden border border-surface-700/50 min-h-[320px]">
        <MapView
          activeLayer={activeLayer}
          properties={propertiesQuery.data ?? undefined}
          amenities={amenitiesQuery.data ?? undefined}
          onViewStateChange={handleViewStateChange}
          onZoomChange={(z: number) => setZoom(Math.round(z))}
        />
      </div>

      <div className="w-full lg:w-72 shrink-0 mt-4 lg:mt-0 lg:ml-4 space-y-4">
        <div className="glass-panel p-4">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-semibold text-white flex items-center gap-2">
              <Layers className="w-3 h-3 text-brand-400" />
              Map Layers
            </h3>
          </div>
          <div className="space-y-1">
            {LAYERS.map((layer) => {
              const isLoading =
                (layer.id === "properties" && propertiesQuery.isFetching) ||
                (layer.id === "amenities" && amenitiesQuery.isFetching);
              return (
                <button
                  key={layer.id}
                  onClick={() => setActiveLayer(layer.id)}
                  className={`w-full text-left px-3 py-2 rounded-lg text-sm transition-all flex items-center justify-between ${
                    activeLayer === layer.id
                      ? "bg-brand-600/20 text-brand-300 border border-brand-600/30"
                      : "text-surface-300 hover:bg-surface-800"
                  }`}
                >
                  <span>{layer.label}</span>
                  {isLoading && (
                    <div className="w-3 h-3 rounded-full border-2 border-brand-400 border-t-transparent animate-spin" />
                  )}
                </button>
              );
            })}
          </div>
        </div>

        {activeLayer === "amenities" && (
          <div className="glass-panel p-4">
            <div className="flex items-center justify-between mb-3">
              <h3 className="text-sm font-semibold text-white flex items-center gap-2">
                <MapPin className="w-3 h-3 text-brand-400" />
                Amenity Categories
              </h3>
              {filters.amenityCategory && (
                <button
                  onClick={() => setFilters((f) => ({ ...f, amenityCategory: null }))}
                  className="text-[11px] text-brand-300 hover:text-brand-200"
                >
                  Clear
                </button>
              )}
            </div>
            <p className="text-[11px] text-surface-400 mb-3">
              Click a category to isolate it on the map.
            </p>
            <div className="space-y-1">
              {AMENITY_CATEGORIES.map((cat) => {
                const count =
                  amenitiesQuery.data?.features.filter((feat) => {
                    const c = String(feat.properties?.category ?? "other").toLowerCase();
                    return c === cat.key || (cat.aliases ?? []).includes(c);
                  }).length ?? 0;
                const active = filters.amenityCategory === cat.key;
                const dimmed = filters.amenityCategory && !active;
                return (
                  <button
                    key={cat.key}
                    onClick={() =>
                      setFilters((f) => ({
                        ...f,
                        amenityCategory: active ? null : cat.key,
                      }))
                    }
                    className={`w-full flex items-center gap-2 px-2 py-1.5 rounded-lg text-sm transition-all ${
                      active ? "bg-brand-600/20 border border-brand-600/30" : "hover:bg-surface-800"
                    } ${dimmed ? "opacity-40" : ""}`}
                  >
                    <span
                      className="w-2.5 h-2.5 rounded-full shrink-0"
                      style={{ backgroundColor: rgbCss(cat.rgb) }}
                    />
                    <span className="flex-1 text-left text-surface-200">{cat.label}</span>
                    {count > 0 && <span className="text-[11px] text-surface-400">{count}</span>}
                  </button>
                );
              })}
            </div>
          </div>
        )}

        <div className="glass-panel p-4">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-semibold text-white flex items-center gap-2">
              <Filter className="w-3 h-3 text-brand-400" />
              Filters
            </h3>
          </div>
          <div className="space-y-3">
            <select
              className="input-field text-sm"
              value={filters.propertyType ?? ""}
              onChange={(e) =>
                setFilters((f) => ({ ...f, propertyType: e.target.value || null }))
              }
            >
              <option value="">All Property Types</option>
              <option value="house">Houses</option>
              <option value="apartment">Apartments</option>
              <option value="townhouse">Townhouses</option>
              <option value="commercial">Commercial</option>
            </select>
            <div className="flex gap-2">
              <input
                type="number"
                placeholder="Min price"
                className="input-field text-sm w-1/2"
                value={filters.minPrice ?? ""}
                onChange={(e) =>
                  setFilters((f) => ({
                    ...f,
                    minPrice: e.target.value ? Number(e.target.value) : null,
                  }))
                }
              />
              <input
                type="number"
                placeholder="Max price"
                className="input-field text-sm w-1/2"
                value={filters.maxPrice ?? ""}
                onChange={(e) =>
                  setFilters((f) => ({
                    ...f,
                    maxPrice: e.target.value ? Number(e.target.value) : null,
                  }))
                }
              />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
