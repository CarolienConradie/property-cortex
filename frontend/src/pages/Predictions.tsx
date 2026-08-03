import { motion } from "framer-motion";
import { BarChart3, TrendingUp, DollarSign, Brain } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/utils";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  Cell,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import { StatsGridSkeleton, ChartSkeleton } from "@/components/ui/Skeleton";

interface MLModel {
  name: string;
  version: string | null;
  type: string;
  avg_confidence: number | null;
  prediction_count: number;
  last_run: string | null;
}

interface ModelsResponse {
  models: MLModel[];
  stats: {
    total_models: number;
    total_predictions: number;
  };
}

interface FeatureImportance {
  features: { feature: string; importance: number }[];
  based_on_predictions: number;
}

// Turn raw feature keys into readable labels for the chart.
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

export default function Predictions() {
  const { data, isLoading } = useQuery<ModelsResponse>({
    queryKey: ["ml-models"],
    queryFn: () => apiFetch("/ml/models"),
  });

  const { data: importance } = useQuery<FeatureImportance>({
    queryKey: ["ml-feature-importance"],
    queryFn: () => apiFetch("/ml/feature-importance?limit=25"),
  });

  const importanceData =
    importance?.features.map((f) => ({
      label: featureLabel(f.feature),
      importance: f.importance,
    })) ?? [];

  const hasData = data && data.models.length > 0;

  const totalPredictions = data?.stats.total_predictions ?? 0;
  const avgConfidence = data && data.models.length > 0
    ? data.models.reduce((sum, m) => sum + (m.avg_confidence ?? 0), 0) / data.models.length
    : 0;

  if (isLoading) {
    return (
      <div className="space-y-6 animate-fade-in">
        <div>
          <div className="h-7 w-48 bg-surface-800/50 rounded animate-pulse mb-2" />
          <div className="h-4 w-72 bg-surface-800/50 rounded animate-pulse" />
        </div>
        <StatsGridSkeleton count={4} />
        <ChartSkeleton />
        <ChartSkeleton height="h-72" />
      </div>
    );
  }

  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-white">ML Predictions</h1>
        <p className="text-surface-400 text-sm mt-1">
          Property value predictions powered by ensemble machine learning models
        </p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-4 gap-4">
        {[
          { label: "Total Predictions", value: totalPredictions.toLocaleString(), icon: DollarSign, color: "text-brand-300" },
          { label: "Active Models", value: data?.stats.total_models.toLocaleString() ?? "0", icon: TrendingUp, color: "text-emerald-300" },
          { label: "Avg Confidence", value: avgConfidence > 0 ? `${(avgConfidence * 100).toFixed(1)}%` : "-", icon: Brain, color: "text-violet-300" },
          { label: "Model Types", value: data?.models.length ? [...new Set(data.models.map((m) => m.type))].length.toLocaleString() : "0", icon: BarChart3, color: "text-amber-300" },
        ].map((stat, i) => (
          <motion.div
            key={stat.label}
            initial={{ opacity: 0, y: 20 }}
            animate={{ opacity: 1, y: 0 }}
            transition={{ delay: i * 0.1 }}
            className="stat-card"
          >
            <div className="flex items-center justify-between mb-2">
              <p className="text-sm text-surface-400">{stat.label}</p>
              <stat.icon className={`w-4 h-4 ${stat.color}`} />
            </div>
            <p className={`text-xl font-bold ${stat.color}`}>{stat.value}</p>
          </motion.div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.4 }}
          className="glass-panel p-6"
        >
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-lg font-semibold text-white">Model Registry</h2>
            <Brain className="w-4 h-4 text-brand-400" />
          </div>
          {hasData ? (
            <table className="w-full">
              <thead>
                <tr className="border-b border-surface-700/50">
                  <th className="text-left p-2 text-sm font-medium text-surface-400">Model</th>
                  <th className="text-left p-2 text-sm font-medium text-surface-400">Type</th>
                  <th className="text-left p-2 text-sm font-medium text-surface-400">Predictions</th>
                </tr>
              </thead>
              <tbody>
                {data.models.slice(0, 10).map((model) => (
                  <tr key={model.name} className="border-b border-surface-700/50 last:border-0">
                    <td className="p-2 text-sm text-white">{model.name}</td>
                    <td className="p-2 text-sm text-surface-300">{model.type}</td>
                    <td className="p-2 text-sm text-surface-300">{model.prediction_count}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          ) : (
            <div className="py-8 text-center">
              <Brain className="w-10 h-10 text-surface-600 mx-auto mb-3" />
              <p className="text-surface-400 text-sm">No models trained yet.</p>
              <p className="text-surface-600 text-xs mt-1">Train a model to see predictions and feature importance.</p>
            </div>
          )}
        </motion.div>

        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.5 }}
          className="glass-panel p-6"
        >
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-lg font-semibold text-white">Feature Importance</h2>
            {importance && importanceData.length > 0 && (
              <span className="text-xs text-surface-500">
                averaged over {importance.based_on_predictions} predictions
              </span>
            )}
          </div>
          {importanceData.length > 0 ? (
            <ResponsiveContainer width="100%" height={340}>
              <BarChart
                data={importanceData}
                layout="vertical"
                margin={{ left: 20, right: 24 }}
              >
                <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" horizontal={false} />
                <XAxis
                  type="number"
                  stroke="#64748b"
                  tick={{ fill: "#94a3b8", fontSize: 12 }}
                  tickFormatter={(v) => `${v}%`}
                />
                <YAxis
                  type="category"
                  dataKey="label"
                  width={120}
                  stroke="#64748b"
                  tick={{ fill: "#cbd5e1", fontSize: 12 }}
                />
                <Tooltip
                  cursor={{ fill: "rgba(148,163,184,0.08)" }}
                  contentStyle={{
                    background: "#0f172a",
                    border: "1px solid rgba(148,163,184,0.25)",
                    borderRadius: 10,
                    color: "#e2e8f0",
                  }}
                  formatter={(v: number) => [`${v}%`, "Importance"]}
                />
                <Bar dataKey="importance" radius={[0, 4, 4, 0]}>
                  {importanceData.map((_, i) => (
                    <Cell key={i} fill={i === 0 ? "#0ea5e9" : "#3b82f6"} fillOpacity={i === 0 ? 1 : 0.7} />
                  ))}
                </Bar>
              </BarChart>
            </ResponsiveContainer>
          ) : (
            <div className="py-8 text-center">
              <BarChart3 className="w-10 h-10 text-surface-600 mx-auto mb-3" />
              <p className="text-surface-400 text-sm">Feature importance unavailable.</p>
              <p className="text-surface-600 text-xs mt-1">Train a model to see which features drive predictions.</p>
            </div>
          )}
        </motion.div>
      </div>
    </div>
  );
}
