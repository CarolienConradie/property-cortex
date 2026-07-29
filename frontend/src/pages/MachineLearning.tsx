import { motion } from "framer-motion";
import { Brain, TrendingUp, BarChart3, Box, GitBranch, Eye } from "lucide-react";

const models = [
  { name: "Ensemble Valuation v1", type: "XGBoost + LightGBM + CatBoost", accuracy: "87.3%", status: "production" },
  { name: "Rental Prediction v1", type: "Gradient Boosting", accuracy: "82.1%", status: "production" },
  { name: "Appreciation Forecast v1", type: "Time Series (Prophet)", accuracy: "79.5%", status: "staging" },
  { name: "Investment Score v1", type: "Weighted Ensemble", accuracy: "84.2%", status: "production" },
  { name: "Neighbourhood Clustering v1", type: "K-Means + HDBSCAN", accuracy: "91.0%", status: "production" },
  { name: "Similar Property v1", type: "KNN + Feature Embeddings", accuracy: "86.7%", status: "staging" },
];

export default function MachineLearning() {
  return (
    <div className="space-y-6 animate-fade-in">
      <div>
        <h1 className="text-2xl font-bold text-white">Machine Learning</h1>
        <p className="text-surface-400 text-sm mt-1">Model management, training pipelines, and experiment tracking</p>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {[
          { label: "Active Models", value: "6", icon: Brain, color: "text-brand-300" },
          { label: "Avg Accuracy", value: "85.1%", icon: TrendingUp, color: "text-emerald-300" },
          { label: "Experiments Tracked", value: "47", icon: GitBranch, color: "text-violet-300" },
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
        <table className="w-full">
          <thead>
            <tr className="border-b border-surface-700/50 bg-surface-800/50">
              <th className="text-left p-4 text-sm font-medium text-surface-400">Model</th>
              <th className="text-left p-4 text-sm font-medium text-surface-400">Type</th>
              <th className="text-left p-4 text-sm font-medium text-surface-400">Accuracy</th>
              <th className="text-left p-4 text-sm font-medium text-surface-400">Status</th>
            </tr>
          </thead>
          <tbody>
            {models.map((model) => (
              <tr key={model.name} className="border-b border-surface-700/50 last:border-0 hover:bg-surface-800/30 transition-colors">
                <td className="p-4 text-sm text-white font-medium">{model.name}</td>
                <td className="p-4 text-sm text-surface-300">{model.type}</td>
                <td className="p-4 text-sm font-mono text-emerald-300">{model.accuracy}</td>
                <td className="p-4">
                  <span className={`px-2 py-1 rounded text-xs font-medium ${
                    model.status === "production"
                      ? "bg-emerald-500/20 text-emerald-300"
                      : "bg-amber-500/20 text-amber-300"
                  }`}>
                    {model.status}
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
