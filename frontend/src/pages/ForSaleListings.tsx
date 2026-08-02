import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { Search, Grid3X3, List, ExternalLink } from "lucide-react";
import { apiFetch, formatCurrency } from "@/lib/utils";

interface Listing {
  id: string;
  listing_id: string;
  title: string | null;
  price: number;
  bedrooms: number | null;
  bathrooms: number | null;
  parking: number | null;
  floor_area_sq_m: number | null;
  erf_size_sq_m: number | null;
  address: string | null;
  suburb: string | null;
  city: string | null;
  latitude: number | null;
  longitude: number | null;
  listing_url: string | null;
  image_url: string | null;
  source: string;
  listing_date: string;
  is_active: boolean;
  created_at: string;
  location_accuracy: string | null;
}

interface SearchResponse {
  total: number;
  page: number;
  page_size: number;
  results: Listing[];
}

function ListingImage({
  url,
  alt,
  className,
}: {
  url: string | null;
  alt: string;
  className: string;
}) {
  const [error, setError] = useState(false);

  if (!url || error) {
    return (
      <div
        className={`${className} bg-gradient-to-br from-surface-800 to-surface-700 flex items-center justify-center`}
      >
        <span className="text-surface-500 text-xs">No image</span>
      </div>
    );
  }

  return <img src={url} alt={alt} loading="lazy" className={className} onError={() => setError(true)} />;
}

export default function ForSaleListings() {
  const [searchSuburb, setSearchSuburb] = useState("");
  const [source, setSource] = useState("");
  const [minPrice, setMinPrice] = useState("");
  const [maxPrice, setMaxPrice] = useState("");
  const [minBedrooms, setMinBedrooms] = useState(0);
  const [viewMode, setViewMode] = useState<"grid" | "list">("grid");
  const [page, setPage] = useState(1);

  const params = new URLSearchParams({ page: String(page), page_size: "20" });
  if (searchSuburb) params.set("suburb", searchSuburb);
  if (source) params.set("source", source);
  if (minPrice) params.set("min_price", minPrice);
  if (maxPrice) params.set("max_price", maxPrice);
  if (minBedrooms) params.set("min_bedrooms", String(minBedrooms));

  const { data, isLoading } = useQuery<SearchResponse>({
    queryKey: ["for-sale-listings", searchSuburb, source, minPrice, maxPrice, minBedrooms, page],
    queryFn: () => apiFetch(`/for-sale-listings/search?${params}`),
  });

  const { data: sourcesData } = useQuery<{ sources: string[] }>({
    queryKey: ["for-sale-sources"],
    queryFn: () => apiFetch("/for-sale-listings/sources"),
  });

  const totalPages = data ? Math.ceil(data.total / data.page_size) : 0;

  const sourceLabel = (s: string) => {
    if (s === "rawson") return "Rawson";
    if (s === "property24") return "Property24";
    if (s === "privateproperty") return "Private Property";
    return s;
  };

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">For Sale Listings</h1>
          <p className="text-surface-400 text-sm mt-1">
            {data ? `${data.total.toLocaleString()} listings` : "Loading..."} scraped from real estate portals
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
        <div className="flex gap-4 flex-wrap">
          <div className="relative flex-1 min-w-[200px]">
            <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-surface-400" />
            <input
              type="text"
              placeholder="Search suburb..."
              value={searchSuburb}
              onChange={(e) => { setSearchSuburb(e.target.value); setPage(1); }}
              className="input-field pl-10"
            />
          </div>
          <select
            value={source}
            onChange={(e) => { setSource(e.target.value); setPage(1); }}
            className="input-field w-36"
          >
            <option value="">All Sources</option>
            {sourcesData?.sources.map((s) => (
              <option key={s} value={s}>{sourceLabel(s)}</option>
            ))}
          </select>
          <input
            type="number"
            placeholder="Min price"
            value={minPrice}
            onChange={(e) => { setMinPrice(e.target.value); setPage(1); }}
            className="input-field w-32"
          />
          <input
            type="number"
            placeholder="Max price"
            value={maxPrice}
            onChange={(e) => { setMaxPrice(e.target.value); setPage(1); }}
            className="input-field w-32"
          />
          <select
            value={minBedrooms}
            onChange={(e) => { setMinBedrooms(Number(e.target.value)); setPage(1); }}
            className="input-field w-32"
          >
            <option value={0}>Any Beds</option>
            <option value={1}>1+ Bed</option>
            <option value={2}>2+ Beds</option>
            <option value={3}>3+ Beds</option>
            <option value={4}>4+ Beds</option>
            <option value={5}>5+ Beds</option>
          </select>
        </div>
      </div>

      <div className={`grid ${viewMode === "grid" ? "grid-cols-1 md:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4" : "grid-cols-1"} gap-4`}>
        {isLoading ? (
          Array.from({ length: 8 }).map((_, i) => (
            <div key={i} className="glass-panel p-4 animate-pulse">
              <div className="w-full h-20 bg-surface-800/50 rounded-lg mb-3" />
              <div className="space-y-2">
                <div className="h-3 w-20 bg-surface-800/50 rounded" />
                <div className="h-4 w-32 bg-surface-800/50 rounded" />
                <div className="h-3 w-24 bg-surface-800/50 rounded" />
              </div>
            </div>
          ))
        ) : (
          data?.results.map((listing, i) => (
            <motion.div
              key={listing.id}
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: i * 0.03 }}
              className={`glass-panel p-4 ${viewMode === "list" ? "flex items-center gap-4" : ""}`}
            >
              <div className={viewMode === "list" ? "flex-1 flex items-center gap-4 w-full" : ""}>
                <ListingImage
                  url={listing.image_url}
                  alt={listing.title ?? "Property listing"}
                  className={
                    viewMode === "list"
                      ? "w-28 h-24 rounded-lg object-cover flex-shrink-0"
                      : "w-full h-36 rounded-lg object-cover mb-3"
                  }
                />
                <div className={`${viewMode === "list" ? "flex-1" : ""}`}>
                  <div className="flex items-center justify-between mb-1">
                    <div className="flex items-center gap-2">
                      <span className="text-lg font-bold text-white">
                        {formatCurrency(listing.price)}
                      </span>
                      {listing.location_accuracy === "suburb" && (
                        <span className="text-[10px] px-1.5 py-0.5 rounded-full bg-amber-500/20 text-amber-400 font-medium">
                          Estimated
                        </span>
                      )}
                    </div>
                    <span className={`text-xs px-2 py-0.5 rounded-full ${
                      listing.source === "property24"
                        ? "bg-brand-600/20 text-brand-400"
                        : "bg-emerald-600/20 text-emerald-400"
                    }`}>
                      {sourceLabel(listing.source)}
                    </span>
                  </div>
                  <p className="text-sm text-surface-300 mb-2">{listing.title || "For Sale"}</p>
                  <div className="flex items-center gap-3 text-sm text-surface-400 mb-1">
                    {listing.bedrooms != null && <span>{listing.bedrooms} bed</span>}
                    {listing.bathrooms != null && <span>{listing.bathrooms} bath</span>}
                    {listing.parking != null && <span>{listing.parking} park</span>}
                    {listing.floor_area_sq_m && <span>{listing.floor_area_sq_m.toFixed(0)} m²</span>}
                    {listing.erf_size_sq_m && <span>Erf {listing.erf_size_sq_m.toFixed(0)} m²</span>}
                  </div>
                  <p className="text-xs text-surface-500">
                    {[listing.suburb, listing.city].filter(Boolean).join(", ")}
                  </p>
                  {viewMode === "list" && listing.listing_url && (
                    <div className="mt-2">
                      <a
                        href={listing.listing_url}
                        target="_blank"
                        rel="noopener noreferrer"
                        className="inline-flex items-center gap-1 text-xs text-brand-400 hover:text-brand-300"
                      >
                        <ExternalLink className="w-3 h-3" />
                        View listing
                      </a>
                    </div>
                  )}
                </div>
                {viewMode === "grid" && listing.listing_url && (
                  <div className="mt-3 pt-3 border-t border-surface-700/50">
                    <a
                      href={listing.listing_url}
                      target="_blank"
                      rel="noopener noreferrer"
                      className="flex items-center justify-center gap-1.5 text-xs text-brand-400 hover:text-brand-300 w-full"
                    >
                      <ExternalLink className="w-3 h-3" />
                      View on {sourceLabel(listing.source)}
                    </a>
                  </div>
                )}
              </div>
            </motion.div>
          ))
        )}
      </div>

      {totalPages > 1 && (
        <div className="flex items-center justify-center gap-2">
          <button
            onClick={() => setPage(p => Math.max(1, p - 1))}
            disabled={page <= 1}
            className="btn-secondary text-sm disabled:opacity-30"
          >
            Previous
          </button>
          <span className="text-sm text-surface-400">
            Page {page} of {totalPages}
          </span>
          <button
            onClick={() => setPage(p => Math.min(totalPages, p + 1))}
            disabled={page >= totalPages}
            className="btn-secondary text-sm disabled:opacity-30"
          >
            Next
          </button>
        </div>
      )}
    </div>
  );
}
