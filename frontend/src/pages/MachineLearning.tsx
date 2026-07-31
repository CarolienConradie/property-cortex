import { motion } from "framer-motion";
import { Brain, TrendingUp, GitBranch } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/utils";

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

export default function MachineLearning() {
  const { data, isLoading } = useQuery<ModelsResponse>({
    queryKey: ["ml-models"],
    queryFn: () => apiFetch("/ml/models"),
  });

  const hasModels = data && data.models.length > 0;

  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-white">Machine Learning</h1>
        <p className="text-surface-400 text-sm mt-1">Model management, training pipelines, and experiment tracking</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {[
          { label: "Active Models", value: data?.stats.total_models.toLocaleString() ?? "0", icon: Brain, color: "text-brand-300" },
          { label: "Total Predictions", value: data?.stats.total_predictions.toLocaleString() ?? "0", icon: TrendingUp, color: "text-emerald-300" },
          { label: "Avg Confidence", value: hasModels
            ? `${(data.models.reduce((s, m) => s + (m.avg_confidence ?? 0), 0) / data.models.length * 100).toFixed(1)}%`
            : "-", icon: GitBranch, color: "text-violet-300" },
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

      <div className="glass-panel overflow-hidden">
        <div className="p-4 border-b border-surface-700/50">
          <h2 className="text-lg font-semibold text-white">Model Registry</h2>
        </div>
        {isLoading ? (
          <div className="p-8 text-center">
            <div className="w-6 h-6 border-2 border-brand-400 border-t-transparent rounded-full animate-spin mx-auto" />
          </div>
        ) : hasModels ? (
          <table className="w-full">
            <thead>
              <tr className="border-b border-surface-700/50 bg-surface-800/50">
                <th className="text-left p-4 text-sm font-medium text-surface-400">Model</th>
                <th className="text-left p-4 text-sm font-medium text-surface-400">Type</th>
                <th className="text-left p-4 text-sm font-medium text-surface-400">Confidence</th>
                <th className="text-left p-4 text-sm font-medium text-surface-400">Predictions</th>
                <th className="text-left p-4 text-sm font-medium text-surface-400">Last Run</th>
              </tr>
            </thead>
            <tbody>
              {data.models.map((model) => (
                <tr key={model.name} className="border-b border-surface-700/50 last:border-0 hover:bg-surface-800/30 transition-colors">
                  <td className="p-4 text-sm text-white font-medium">{model.name}</td>
                  <td className="p-4 text-sm text-surface-300">{model.type}</td>
                  <td className="p-4 text-sm font-mono text-emerald-300">
                    {model.avg_confidence != null ? `${(model.avg_confidence * 100).toFixed(1)}%` : "-"}
                  </td>
                  <td className="p-4 text-sm text-surface-300">{model.prediction_count}</td>
                  <td className="p-4 text-sm text-surface-300 font-mono">
                    {model.last_run ? new Date(model.last_run).toLocaleDateString("en-ZA") : "-"}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : (
          <div className="p-12 text-center">
            <Brain className="w-12 h-12 text-surface-600 mx-auto mb-4" />
            <h3 className="text-lg font-medium text-surface-300 mb-2">No models registered</h3>
            <p className="text-sm text-surface-500 max-w-md mx-auto">
              Train a model using the prediction pipeline to see it appear in the registry.
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
