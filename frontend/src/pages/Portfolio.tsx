import { Link } from "react-router-dom";
import { useQueries } from "@tanstack/react-query";
import { motion } from "framer-motion";
import { PieChart, Plus, TrendingUp, Home as HomeIcon, X } from "lucide-react";
import { apiFetch, formatCurrency } from "@/lib/utils";
import { usePortfolioStore } from "@/stores/usePortfolioStore";

interface Property {
  id: string;
  property_type: string;
  bedrooms: number | null;
  bathrooms: number | null;
  floor_area_sq_m: number | null;
  suburb_code: string | null;
}

interface Shap {
  available: boolean;
  prediction_value?: number;
}

export default function Portfolio() {
  const propertyIds = usePortfolioStore((s) => s.propertyIds);
  const remove = usePortfolioStore((s) => s.remove);

  const results = useQueries({
    queries: propertyIds.map((id) => ({
      queryKey: ["portfolio-item", id],
      queryFn: async () => {
        const [property, shap] = await Promise.all([
          apiFetch<Property>(`/properties/${id}`),
          apiFetch<Shap>(`/ml/shap/${id}`).catch(() => ({ available: false }) as Shap),
        ]);
        return { property, value: shap.available ? (shap.prediction_value ?? null) : null };
      },
    })),
  });

  const items = results
    .map((r, i) => ({ id: propertyIds[i], data: r.data }))
    .filter((x) => x.data);

  const totalValue = items.reduce((sum, x) => sum + (x.data!.value ?? 0), 0);
  const valuedCount = items.filter((x) => x.data!.value != null).length;

  if (propertyIds.length === 0) {
    return (
      <div className="space-y-6 animate-fade-in">
        <div>
          <h1 className="text-2xl font-bold text-white">Portfolio</h1>
          <p className="text-surface-400 text-sm mt-1">Track and value the properties you're watching</p>
        </div>
        <div className="glass-panel p-12 flex flex-col items-center justify-center text-center">
          <div className="w-16 h-16 rounded-xl bg-gradient-to-br from-brand-500/20 to-brand-600/10 border border-brand-500/20 flex items-center justify-center mb-4">
            <PieChart className="w-8 h-8 text-brand-400" />
          </div>
          <h3 className="text-lg font-semibold text-white mb-2">No properties yet</h3>
          <p className="text-surface-400 text-sm mb-4 max-w-sm">
            Open any property from Property Search and tap &ldquo;Add to portfolio&rdquo; to track
            its model valuation here.
          </p>
          <Link to="/properties" className="btn-primary inline-flex items-center gap-2">
            <Plus className="w-4 h-4" />
            Browse properties
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-start justify-between flex-wrap gap-3">
        <div>
          <h1 className="text-2xl font-bold text-white">Portfolio</h1>
          <p className="text-surface-400 text-sm mt-1">Track and value the properties you're watching</p>
        </div>
        <Link to="/properties" className="btn-primary inline-flex items-center gap-2">
          <Plus className="w-4 h-4" />
          Add property
        </Link>
      </div>

      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        {[
          { label: "Properties", value: String(propertyIds.length), icon: HomeIcon },
          { label: "Estimated total value", value: formatCurrency(totalValue), icon: TrendingUp },
          {
            label: "Valued by model",
            value: `${valuedCount} / ${propertyIds.length}`,
            icon: PieChart,
          },
        ].map((s) => (
          <div key={s.label} className="glass-panel p-5">
            <div className="flex items-center gap-2 text-xs text-surface-400 mb-1">
              <s.icon className="w-3.5 h-3.5 text-brand-400" />
              {s.label}
            </div>
            <p className="text-2xl font-bold gradient-text">{s.value}</p>
          </div>
        ))}
      </div>

      <div className="space-y-3">
        {items.map((x, i) => (
          <motion.div
            key={x.id}
            initial={{ opacity: 0, y: 10 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: i * 0.04 }}
            className="glass-panel p-4 flex items-center justify-between gap-4"
          >
            <Link to={`/properties/${x.id}`} className="flex-1 min-w-0">
              <p className="text-sm font-semibold text-white capitalize">
                {x.data!.property.property_type}{" "}
                <span className="text-surface-500 font-mono text-xs">#{x.id.slice(0, 8)}</span>
              </p>
              <p className="text-xs text-surface-400 mt-0.5">
                {x.data!.property.bedrooms ?? "?"} bed · {x.data!.property.bathrooms ?? "?"} bath
                {x.data!.property.floor_area_sq_m
                  ? ` · ${x.data!.property.floor_area_sq_m.toFixed(0)} m²`
                  : ""}
              </p>
            </Link>
            <div className="text-right">
              <p className="text-sm font-semibold text-white">
                {x.data!.value != null ? formatCurrency(x.data!.value) : "Not valued"}
              </p>
              <p className="text-[11px] text-surface-500">estimated</p>
            </div>
            <button
              onClick={() => remove(x.id)}
              className="p-1.5 rounded-lg text-surface-500 hover:text-red-400 hover:bg-surface-800"
              aria-label="Remove from portfolio"
            >
              <X className="w-4 h-4" />
            </button>
          </motion.div>
        ))}
      </div>
    </div>
  );
}
