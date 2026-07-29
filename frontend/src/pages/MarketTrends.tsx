import { useState, useEffect } from "react";
import { motion } from "framer-motion";
import { TrendingUp, Calendar } from "lucide-react";
import { StatsGridSkeleton, ChartSkeleton } from "@/components/ui/Skeleton";
import {
  LineChart,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Area,
  AreaChart,
} from "recharts";

const mockTrends = [
  { year: "2020", price: 1450000, sales: 1250 },
  { year: "2021", price: 1580000, sales: 1480 },
  { year: "2022", price: 1720000, sales: 1350 },
  { year: "2023", price: 1810000, sales: 1180 },
  { year: "2024", price: 1880000, sales: 1390 },
  { year: "2025", price: 1960000, sales: 1520 },
  { year: "2026", price: 2060000, sales: null },
];

export default function MarketTrends() {
  const [selectedSuburb, setSelectedSuburb] = useState("All Cape Town");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const timer = setTimeout(() => setLoading(false), 700);
    return () => clearTimeout(timer);
  }, []);

  if (loading) {
    return (
      <div className="space-y-6 animate-fade-in">
        <div className="flex items-center justify-between">
          <div>
            <div className="h-7 w-48 bg-surface-800/50 rounded animate-pulse mb-2" />
            <div className="h-4 w-72 bg-surface-800/50 rounded animate-pulse" />
          </div>
          <div className="h-9 w-48 bg-surface-800/50 rounded-lg animate-pulse" />
        </div>
        <StatsGridSkeleton count={3} />
        <ChartSkeleton />
        <ChartSkeleton height="h-72" />
      </div>
    );
  }

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">Market Trends</h1>
          <p className="text-surface-400 text-sm mt-1">
            Historical price trends and market analysis for Cape Town suburbs
          </p>
        </div>
        <select className="input-field w-48">
          <option>All Cape Town</option>
          <option>Claremont</option>
          <option>Durbanville</option>
          <option>Sea Point</option>
          <option>Rondebosch</option>
          <option>Stellenbosch</option>
        </select>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
        {[
          { label: "Median Price", value: "R 2,060,000", change: "+5.1%", color: "text-brand-300" },
          { label: "Avg Price/Sqm", value: "R 18,450", change: "+3.8%", color: "text-emerald-300" },
          { label: "Sales Volume (YTD)", value: "1,520", change: "+9.3%", color: "text-violet-300" },
        ].map((stat) => (
          <div key={stat.label} className="stat-card">
            <p className="text-sm text-surface-400">{stat.label}</p>
            <p className={`text-xl font-bold mt-1 ${stat.color}`}>{stat.value}</p>
            <p className="text-xs text-emerald-400 mt-1">{stat.change} YoY</p>
          </div>
        ))}
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          className="glass-panel p-6"
        >
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-lg font-semibold text-white">Price Trends</h2>
            <TrendingUp className="w-4 h-4 text-brand-400" />
          </div>
          <ResponsiveContainer width="100%" height={300}>
            <AreaChart data={mockTrends}>
              <defs>
                <linearGradient id="priceGradient" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#0ea5e9" stopOpacity={0.3} />
                  <stop offset="95%" stopColor="#0ea5e9" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="year" stroke="#64748b" fontSize={12} />
              <YAxis stroke="#64748b" fontSize={12} tickFormatter={(v) => `R${(v / 1000000).toFixed(1)}M`} />
              <Tooltip
                contentStyle={{
                  background: "#1e293b",
                  border: "1px solid #334155",
                  borderRadius: "8px",
                  color: "#f1f5f9",
                }}
              />
              <Area type="monotone" dataKey="price" stroke="#0ea5e9" fill="url(#priceGradient)" strokeWidth={2} />
            </AreaChart>
          </ResponsiveContainer>
        </motion.div>

        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.1 }}
          className="glass-panel p-6"
        >
          <div className="flex items-center justify-between mb-4">
            <h2 className="text-lg font-semibold text-white">Sales Volume</h2>
            <Calendar className="w-4 h-4 text-brand-400" />
          </div>
          <ResponsiveContainer width="100%" height={300}>
            <AreaChart data={mockTrends}>
              <defs>
                <linearGradient id="salesGradient" x1="0" y1="0" x2="0" y2="1">
                  <stop offset="5%" stopColor="#10b981" stopOpacity={0.3} />
                  <stop offset="95%" stopColor="#10b981" stopOpacity={0} />
                </linearGradient>
              </defs>
              <CartesianGrid strokeDasharray="3 3" stroke="#1e293b" />
              <XAxis dataKey="year" stroke="#64748b" fontSize={12} />
              <YAxis stroke="#64748b" fontSize={12} />
              <Tooltip
                contentStyle={{
                  background: "#1e293b",
                  border: "1px solid #334155",
                  borderRadius: "8px",
                  color: "#f1f5f9",
                }}
              />
              <Area type="monotone" dataKey="sales" stroke="#10b981" fill="url(#salesGradient)" strokeWidth={2} />
            </AreaChart>
          </ResponsiveContainer>
        </motion.div>
      </div>
    </div>
  );
}
