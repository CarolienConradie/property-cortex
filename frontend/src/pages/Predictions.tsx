import { useState, useEffect } from "react";
import { motion } from "framer-motion";
import { BarChart3, TrendingUp, DollarSign, Brain } from "lucide-react";
import {
  BarChart,
  Bar,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  LineChart,
  Line,
} from "recharts";
import { StatsGridSkeleton, ChartSkeleton } from "@/components/ui/Skeleton";

const mockProjection = [
  { year: "2026", value: 2060000, lower: 1751000, upper: 2369000 },
  { year: "2027", value: 2183600, lower: 1856060, upper: 2511140 },
  { year: "2028", value: 2314616, lower: 1967424, upper: 2661808 },
  { year: "2029", value: 2453493, lower: 2085469, upper: 2821517 },
  { year: "2030", value: 2600703, lower: 2210597, upper: 2990808 },
  { year: "2031", value: 2756745, lower: 2343233, upper: 3170257 },
];

const features = [
  { name: "Erf Size", importance: 0.32 },
  { name: "Location", importance: 0.28 },
  { name: "Floor Area", importance: 0.18 },
  { name: "Bedrooms", importance: 0.12 },
  { name: "Year Built", importance: 0.07 },
  { name: "Amenities", importance: 0.03 },
];

export default function Predictions() {
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const timer = setTimeout(() => setLoading(false), 800);
    return () => clearTimeout(timer);
  }, []);

  if (loading) {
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
          { label: "Current Estimate", value: "R 2,060,000", icon: DollarSign, color: "text-brand-300" },
          { label: "5-Year Projection", value: "R 2,756,745", icon: TrendingUp, color: "text-emerald-300" },
          { label: "Confidence Range", value: "±14.8%", icon: Brain, color: "text-violet-300" },
          { label: "Model Accuracy", value: "87.3%", icon: BarChart3, color: "text-amber-300" },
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
            <h2 className="text-lg font-semibold text-white">Value Projection (5-Year)</h2>
            <TrendingUp className="w-4 h-4 text-brand-400" />
          </div>
          <ResponsiveContainer width="100%" height={300}>
            <LineChart data={mockProjection}>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="year" stroke="#64748b" fontSize={12} />
              <YAxis stroke="#64748b" fontSize={12} tickFormatter={(v) => `R${(v / 1000000).toFixed(1)}M`} />
              <Tooltip
                contentStyle={{ background: "#1e293b", border: "1px solid #334155", borderRadius: "8px", color: "#f1f5f9" }}
              />
              <Line type="monotone" dataKey="value" stroke="#0ea5e9" strokeWidth={2} dot={{ fill: "#0ea5e9" }} />
              <Line type="monotone" dataKey="upper" stroke="#0ea5e9" strokeWidth={1} strokeDasharray="4 4" opacity={0.4} />
              <Line type="monotone" dataKey="lower" stroke="#0ea5e9" strokeWidth={1} strokeDasharray="4 4" opacity={0.4} />
            </LineChart>
          </ResponsiveContainer>
        </motion.div>

        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.5 }}
          className="glass-panel p-6"
        >
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-lg font-semibold text-white">Feature Importance</h2>
            <Brain className="w-4 h-4 text-violet-400" />
          </div>
          <ResponsiveContainer width="100%" height={300}>
            <BarChart data={features} layout="vertical">
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" horizontal={false} />
              <XAxis type="number" stroke="#64748b" fontSize={12} tickFormatter={(v) => `${(v * 100).toFixed(0)}%`} />
              <YAxis dataKey="name" type="category" stroke="#64748b" fontSize={12} width={100} />
              <Tooltip
                contentStyle={{ background: "#1e293b", border: "1px solid #334155", borderRadius: "8px", color: "#f1f5f9" }}
                formatter={(v: number) => `${(v * 100).toFixed(1)}%`}
              />
              <Bar dataKey="importance" fill="#0ea5e9" radius={[0, 4, 4, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </motion.div>
      </div>
    </div>
  );
}
