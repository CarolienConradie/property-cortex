import { useParams, Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { ArrowLeft, Home as HomeIcon, Sparkles, Plus, Check } from "lucide-react";
import { usePortfolioStore } from "@/stores/usePortfolioStore";
import { apiFetch } from "@/lib/utils";
import ValuationExplanation from "@/components/property/ValuationExplanation";

interface Property {
  id: string;
  property_type: string;
  bedrooms: number | null;
  bathrooms: number | null;
  erf_size_sq_m: number | null;
  floor_area_sq_m: number | null;
  parking: number | null;
  garage: number | null;
  year_built: number | null;
  has_pool: boolean;
  has_security: boolean;
  has_fibre: boolean;
  has_solar: boolean;
  has_inverter: boolean;
  suburb_code: string | null;
}

export default function PropertyDetail() {
  const { id } = useParams<{ id: string }>();
  const portfolioIds = usePortfolioStore((s) => s.propertyIds);
  const togglePortfolio = usePortfolioStore((s) => s.toggle);
  const inPortfolio = id ? portfolioIds.includes(id) : false;

  const { data: property } = useQuery<Property>({
    queryKey: ["property", id],
    queryFn: () => apiFetch(`/properties/${id}`),
    enabled: !!id,
  });


  const facts = property
    ? [
        property.bedrooms != null ? `${property.bedrooms} bed` : null,
        property.bathrooms != null ? `${property.bathrooms} bath` : null,
        property.erf_size_sq_m ? `Plot ${property.erf_size_sq_m.toFixed(0)} m²` : null,
        property.floor_area_sq_m ? `${property.floor_area_sq_m.toFixed(0)} m² floor` : null,
        property.parking != null ? `${property.parking} parking` : null,
        property.year_built ? `Built ${property.year_built}` : null,
      ].filter(Boolean)
    : [];

  const features = property
    ? (
        [
          ["Pool", property.has_pool],
          ["Security", property.has_security],
          ["Fibre", property.has_fibre],
          ["Solar", property.has_solar],
          ["Inverter", property.has_inverter],
        ] as const
      ).filter(([, v]) => v)
    : [];

  return (
    <div className="space-y-6 animate-fade-in">
      <Link
        to="/properties"
        className="inline-flex items-center gap-2 text-sm text-surface-400 hover:text-surface-200"
      >
        <ArrowLeft className="w-4 h-4" /> Back to search
      </Link>

      <div className="flex items-start justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white capitalize">
            {property?.property_type ?? "Property"}
          </h1>
          <div className="flex items-center gap-3 mt-1">
            <p className="text-surface-400 text-sm font-mono">#{id?.slice(0, 8)}</p>
            <button
              onClick={() => id && togglePortfolio(id)}
              className={`inline-flex items-center gap-1.5 text-xs px-2.5 py-1 rounded-lg border transition-all ${
                inPortfolio
                  ? "bg-brand-600/20 border-brand-600/40 text-brand-300"
                  : "border-surface-700 text-surface-300 hover:bg-surface-800"
              }`}
            >
              {inPortfolio ? <Check className="w-3.5 h-3.5" /> : <Plus className="w-3.5 h-3.5" />}
              {inPortfolio ? "In portfolio" : "Add to portfolio"}
            </button>
          </div>
        </div>
      </div>

      <div className="glass-panel p-5">
        <h2 className="text-sm font-semibold text-white flex items-center gap-2 mb-3">
          <HomeIcon className="w-4 h-4 text-brand-400" /> Property details
        </h2>
        <div className="flex flex-wrap gap-x-4 gap-y-2 text-sm text-surface-300">
          {facts.map((f) => (
            <span key={f as string}>{f}</span>
          ))}
        </div>
        {features.length > 0 && (
          <div className="flex flex-wrap gap-2 mt-3">
            {features.map(([label]) => (
              <span
                key={label}
                className="text-xs px-2 py-0.5 rounded-full bg-brand-600/15 text-brand-300"
              >
                {label}
              </span>
            ))}
          </div>
        )}
      </div>

      <div className="glass-panel p-6">
        <div className="flex items-center justify-between mb-1">
          <h2 className="text-lg font-semibold text-white flex items-center gap-2">
            <Sparkles className="w-4 h-4 text-brand-400" /> How the model valued this property
          </h2>
        </div>
        <p className="text-xs text-surface-400 mb-4">
          Served by the same model that <a href="/model-evaluation" className="text-brand-400 underline">the evaluation page</a> scores,
          so what you see here and what the model card reports cannot drift apart.
        </p>
        {id && <ValuationExplanation propertyId={id} />}
      </div>
    </div>
  );
}
