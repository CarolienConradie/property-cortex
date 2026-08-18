import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { Search, SlidersHorizontal, Grid3X3, List } from "lucide-react";
import { apiFetch, formatCurrency } from "@/lib/utils";

// Roll sources are stored as slugs; these are what a reader recognises.
const MUNICIPALITY_LABELS: Record<string, string> = {
  oudtshoorn: "Oudtshoorn",
  theewaterskloof: "Theewaterskloof",
  mosselbay: "Mossel Bay",
  hessequa: "Hessequa",
};

interface Property {
  id: string;
  property_type: string;
  bedrooms: number | null;
  bathrooms: number | null;
  erf_size_sq_m: number;
  floor_area_sq_m: number;
  latitude: number;
  longitude: number;
  street_name: string | null;
  suburb_name: string | null;
  location_accuracy: string | null;
  market_value: number | null;
  municipality: string | null;
}

interface SearchResponse {
  total: number;
  page: number;
  page_size: number;
  results: Property[];
}

export default function PropertySearch() {
  const [searchQuery, setSearchQuery] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [propertyType, setPropertyType] = useState("");
  const [minBedrooms, setMinBedrooms] = useState(0);
  const [viewMode, setViewMode] = useState<"grid" | "list">("grid");
  const [page, setPage] = useState(1);
  const PAGE_SIZE = 24;

  useEffect(() => {
    const timer = setTimeout(() => setDebouncedQuery(searchQuery.trim()), 300);
    return () => clearTimeout(timer);
  }, [searchQuery]);

  const params = new URLSearchParams({
    page: String(page),
    page_size: String(PAGE_SIZE),
    min_bedrooms: String(minBedrooms),
  });
  if (debouncedQuery) params.set("q", debouncedQuery);
  if (propertyType) params.set("property_type", propertyType);

  const { data, isLoading } = useQuery<SearchResponse>({
    queryKey: ["property-search", debouncedQuery, propertyType, minBedrooms, page],
    queryFn: () => apiFetch(`/properties/search?${params}`),
    placeholderData: (previous) => previous,
  });

  // Any filter change invalidates the current page number.
  useEffect(() => {
    setPage(1);
  }, [debouncedQuery, propertyType, minBedrooms]);

  const totalPages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">Property Search</h1>
          <p className="text-surface-400 text-sm mt-1">
            Search across {(data?.total ?? 0).toLocaleString()} properties — every one a real
            municipal valuation
          </p>
        </div>
        <div className="flex items-center gap-2">
          <button
            onClick={() => setViewMode("grid")}
            className={`p-2 rounded-lg ${viewMode === "grid" ? "bg-brand-600/20 text-brand-300" : "text-surface-400 hover:bg-surface-800"}`}
          >
            <Grid3X3 className="w-4 h-4" />
          </button>
          <button
            onClick={() => setViewMode("list")}
            className={`p-2 rounded-lg ${viewMode === "list" ? "bg-brand-600/20 text-brand-300" : "text-surface-400 hover:bg-surface-800"}`}
          >
            <List className="w-4 h-4" />
          </button>
        </div>
      </div>

      <div className="glass-panel p-4">
        <div className="flex gap-4">
          <div className="relative flex-1">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-surface-400" />
            <input
              type="text"
              placeholder="Search by address, suburb, or property ID..."
              value={searchQuery}
              onChange={(e) => setSearchQuery(e.target.value)}
              className="input-field pl-10"
            />
          </div>
          <select
            value={propertyType}
            onChange={(e) => setPropertyType(e.target.value)}
            className="input-field w-40"
          >
            <option value="">All Types</option>
            <option value="house">House</option>
            <option value="apartment">Apartment</option>
            <option value="townhouse">Townhouse</option>
            <option value="vacant_land">Vacant Land</option>
          </select>
          <select
            value={minBedrooms}
            onChange={(e) => setMinBedrooms(Number(e.target.value))}
            className="input-field w-36"
          >
            <option value={0}>Any Bedrooms</option>
            <option value={1}>1+ Bed</option>
            <option value={2}>2+ Beds</option>
            <option value={3}>3+ Beds</option>
            <option value={4}>4+ Beds</option>
            <option value={5}>5+ Beds</option>
          </select>
          <button className="btn-secondary">
            <SlidersHorizontal className="w-4 h-4" />
          </button>
        </div>
      </div>

      <div className={`grid ${viewMode === "grid" ? "grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4" : "grid-cols-1"} gap-4`}>
        {isLoading ? (
          viewMode === "grid" ? (
            Array.from({ length: 8 }).map((_, i) => (
              <div key={i} className="glass-panel p-4 animate-pulse">
                <div className="w-full h-32 bg-surface-800/50 rounded-lg mb-3" />
                <div className="space-y-2">
                  <div className="h-3 w-20 bg-surface-800/50 rounded" />
                  <div className="h-4 w-32 bg-surface-800/50 rounded" />
                  <div className="h-3 w-24 bg-surface-800/50 rounded" />
                </div>
              </div>
            ))
          ) : (
            Array.from({ length: 5 }).map((_, i) => (
              <div key={i} className="glass-panel p-4 animate-pulse flex items-center gap-4">
                <div className="w-24 h-24 bg-surface-800/50 rounded-lg flex-shrink-0" />
                <div className="flex-1 space-y-2">
                  <div className="h-3 w-20 bg-surface-800/50 rounded" />
                  <div className="h-4 w-40 bg-surface-800/50 rounded" />
                  <div className="h-3 w-32 bg-surface-800/50 rounded" />
                </div>
              </div>
            ))
          )
        ) : (
          data?.results.map((property, i) => (
            <motion.div
              key={property.id}
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: i * 0.05 }}
            >
              <Link
                to={`/properties/${property.id}`}
                className={`block glass-panel p-4 cursor-pointer hover:border-brand-500/30 transition-all ${
                  viewMode === "list" ? "flex items-center gap-4" : ""
                }`}
              >
              <div className={viewMode === "list" ? "flex-1" : ""}>
                <div className="flex items-center justify-between mb-2">
                  <div className="flex items-center gap-2">
                    <span className="text-xs font-medium text-brand-400 uppercase">
                      {property.property_type}
                    </span>
                    {property.location_accuracy === "suburb" && (
                      <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-amber-500/20 text-amber-400 font-medium">
                        Estimated
                      </span>
                    )}
                  </div>
                  {property.market_value != null && (
                    <span className="text-sm font-semibold text-white">
                      {formatCurrency(property.market_value)}
                    </span>
                  )}
                </div>
                {property.street_name && (
                  <p className="text-sm text-surface-300 font-medium">{property.street_name}</p>
                )}
                <p className="text-xs text-surface-500 mb-3">
                  {[property.suburb_name, MUNICIPALITY_LABELS[property.municipality ?? ""] ?? property.municipality]
                    .filter(Boolean)
                    .join(" · ") || "Municipal valuation roll"}
                </p>
                <div className="flex items-center gap-3 text-sm text-surface-300">
                  {/* Valuation rolls carry no dwelling attributes, so these are
                      omitted rather than rendered as an empty label. */}
                  {property.bedrooms != null && <span>{property.bedrooms} bed</span>}
                  {property.bathrooms != null && <span>{property.bathrooms} bath</span>}
                  {property.erf_size_sq_m && <span>Erf {property.erf_size_sq_m.toFixed(0)} m²</span>}
                  {property.floor_area_sq_m && <span>{property.floor_area_sq_m.toFixed(0)} m²</span>}
                </div>
              </div>
              </Link>
            </motion.div>
          ))
        )}
      </div>

      {data && data.total > PAGE_SIZE && (
        <div className="flex items-center justify-between gap-4 pt-2">
          <p className="text-xs text-surface-500">
            Showing {((page - 1) * PAGE_SIZE + 1).toLocaleString()}–
            {Math.min(page * PAGE_SIZE, data.total).toLocaleString()} of{" "}
            {data.total.toLocaleString()}
          </p>
          <div className="flex items-center gap-2">
            <button
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              disabled={page === 1}
              className="px-3 py-1.5 rounded-lg text-xs font-medium border border-surface-700 text-surface-300 disabled:opacity-40 disabled:cursor-not-allowed hover:bg-surface-800 transition-colors"
            >
              Previous
            </button>
            <span className="text-xs text-surface-400 font-mono">
              {page} / {totalPages.toLocaleString()}
            </span>
            <button
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              disabled={page >= totalPages}
              className="px-3 py-1.5 rounded-lg text-xs font-medium border border-surface-700 text-surface-300 disabled:opacity-40 disabled:cursor-not-allowed hover:bg-surface-800 transition-colors"
            >
              Next
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
