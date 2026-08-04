import { useParams, Link } from "react-router-dom";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Home as HomeIcon, TrendingUp, Sparkles, Loader2, Plus, Check } from "lucide-react";
import { usePortfolioStore } from "@/stores/usePortfolioStore";
import {
  BarChart,
  Bar,
  Cell,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import { apiFetch, formatCurrency } from "@/lib/utils";
import { ChartSkeleton } from "@/components/ui/Skeleton";
import { tooltipContentStyle, tooltipItemStyle, tooltipLabelStyle, tooltipCursor } from "@/lib/chartTheme";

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

interface ShapResponse {
  available: boolean;
  base_value?: number;
  prediction_value?: number;
  lower_bound?: number | null;
  upper_bound?: number | null;
  confidence_level?: number | null;
  contributions?: { feature: string; value: number }[];
}

function featureLabel(key: string): string {
  const dist = key.match(/^distance_nearest_(.+)_m$/);
  if (dist) return `Dist. to ${dist[1].replace(/_/g, " ")}`;
  const map: Record<string, string> = {
    floor_area_sq_m: "Floor area",
    erf_size_sq_m: "Erf size",
    year_built: "Year built",
    has_pool: "Pool",
    has_fibre: "Fibre",
    has_solar: "Solar",
    has_security: "Security",
    has_inverter: "Inverter",
  };
  return map[key] ?? key.replace(/_/g, " ").replace(/\b\w/g, (c) => c.toUpperCase());
}

function compactZar(v: number): string {
  const a = Math.abs(v);
  if (a >= 1_000_000) return `R${(v / 1_000_000).toFixed(1)}m`;
  if (a >= 1_000) return `R${(v / 1_000).toFixed(0)}k`;
  return `R${v.toFixed(0)}`;
}

interface Step {
  name: string;
  offset: number;
  bar: number;
  value: number;
  kind: "base" | "pos" | "neg" | "total";
}

const STEP_COLORS: Record<Step["kind"], string> = {
  base: "#64748b",
  pos: "#10b981",
  neg: "#f43f5e",
  total: "#0ea5e9",
};

function buildWaterfall(shap: ShapResponse): Step[] {
  const base = shap.base_value ?? 0;
  const prediction = shap.prediction_value ?? 0;
  const contribs = shap.contributions ?? [];

  const top = contribs.slice(0, 8);
  const rest = contribs.slice(8);
  const items = [...top];
  if (rest.length) {
    items.push({ feature: "Other features", value: rest.reduce((s, c) => s + c.value, 0) });
  }

  const steps: Step[] = [
    { name: "Base value", offset: 0, bar: base, value: base, kind: "base" },
  ];
  let running = base;
  for (const c of items) {
    const start = Math.min(running, running + c.value);
    steps.push({
      name: c.feature === "Other features" ? c.feature : featureLabel(c.feature),
      offset: start,
      bar: Math.abs(c.value),
      value: c.value,
      kind: c.value >= 0 ? "pos" : "neg",
    });
    running += c.value;
  }
  steps.push({ name: "Predicted value", offset: 0, bar: prediction, value: prediction, kind: "total" });
  return steps;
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

  const queryClient = useQueryClient();
  const { data: shap, isLoading: shapLoading } = useQuery<ShapResponse>({
    queryKey: ["property-shap", id],
    queryFn: () => apiFetch(`/ml/shap/${id}`),
    enabled: !!id,
  });

  const valueMutation = useMutation({
    mutationFn: () => apiFetch(`/ml/predict/${id}`),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["property-shap", id] }),
  });

  const steps = shap?.available ? buildWaterfall(shap) : [];

  const facts = property
    ? [
        property.bedrooms != null ? `${property.bedrooms} bed` : null,
        property.bathrooms != null ? `${property.bathrooms} bath` : null,
        property.erf_size_sq_m ? `Erf ${property.erf_size_sq_m.toFixed(0)} m²` : null,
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
        {shap?.available && shap.prediction_value != null && (
          <div className="glass-panel px-5 py-3 text-right">
            <p className="text-xs text-surface-400 flex items-center gap-1 justify-end">
              <TrendingUp className="w-3 h-3 text-brand-400" /> Predicted value
            </p>
            <p className="text-2xl font-bold gradient-text">
              {formatCurrency(shap.prediction_value)}
            </p>
            {shap.lower_bound != null && shap.upper_bound != null && (
              <p className="text-[11px] text-surface-500">
                {compactZar(shap.lower_bound)} – {compactZar(shap.upper_bound)}
                {shap.confidence_level != null &&
                  ` · ${Math.round(shap.confidence_level * 100)}% conf.`}
              </p>
            )}
          </div>
        )}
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
          SHAP contributions — each feature pushes the estimate up (green) or down (rose) from the
          model&apos;s base value to the final prediction.
        </p>

        {shapLoading ? (
          <ChartSkeleton height="h-96" />
        ) : steps.length > 0 ? (
          <ResponsiveContainer width="100%" height={420}>
            <BarChart data={steps} layout="vertical" margin={{ left: 24, right: 32 }}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" horizontal={false} />
              <XAxis
                type="number"
                stroke="#64748b"
                tick={{ fill: "#94a3b8", fontSize: 11 }}
                tickFormatter={(v) => compactZar(v)}
                domain={[0, "dataMax"]}
              />
              <YAxis
                type="category"
                dataKey="name"
                width={130}
                stroke="#64748b"
                tick={{ fill: "#cbd5e1", fontSize: 12 }}
              />
              <Tooltip
                cursor={tooltipCursor}
                contentStyle={tooltipContentStyle}
                itemStyle={tooltipItemStyle}
                labelStyle={tooltipLabelStyle}
                formatter={(_v, _n, item) => {
                  const s = item.payload as Step;
                  const sign = s.kind === "pos" ? "+" : s.kind === "neg" ? "−" : "";
                  return [`${sign}${formatCurrency(Math.abs(s.value))}`, "Contribution"];
                }}
              />
              {/* transparent spacer that floats each bar to its start */}
              <Bar dataKey="offset" stackId="w" fill="transparent" />
              <Bar dataKey="bar" stackId="w" radius={[0, 3, 3, 0]}>
                {steps.map((s, i) => (
                  <Cell key={i} fill={STEP_COLORS[s.kind]} />
                ))}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        ) : (
          <div className="py-8 text-center">
            <p className="text-sm text-surface-400 mb-4">
              This property hasn&apos;t been valued by the model yet.
            </p>
            <button
              onClick={() => valueMutation.mutate()}
              disabled={valueMutation.isPending}
              className="btn-primary inline-flex items-center gap-2"
            >
              {valueMutation.isPending ? (
                <>
                  <Loader2 className="w-4 h-4 animate-spin" /> Valuing…
                </>
              ) : (
                <>
                  <Sparkles className="w-4 h-4" /> Value this property
                </>
              )}
            </button>
            {valueMutation.isError && (
              <p className="text-xs text-rose-400 mt-3">
                Couldn&apos;t value this property — the model may not be trained.
              </p>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
