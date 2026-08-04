import { useState } from "react";
import { motion } from "framer-motion";
import { TrendingUp, Calendar } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch, formatCurrency } from "@/lib/utils";
import { StatsGridSkeleton, ChartSkeleton } from "@/components/ui/Skeleton";
import { tooltipContentStyle, tooltipItemStyle, tooltipLabelStyle } from "@/lib/chartTheme";
import {
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ResponsiveContainer,
  Area,
  AreaChart,
} from "recharts";

interface YearlyTrend {
  year: number;
  avg_price: number | null;
  median_price: number | null;
  sales_count: number;
}

interface TrendsResponse {
  suburb_code: string;
  yearly_trends: YearlyTrend[];
}

export default function MarketTrends() {
  const [selectedSuburb, setSelectedSuburb] = useState("");

  const { data: suburbs } = useQuery<{ results: Array<{ code: string; name: string }> }>({
    queryKey: ["suburbs-list"],
    queryFn: () => apiFetch("/suburbs/search?page_size=50"),
  });

  const { data: trends, isLoading } = useQuery<TrendsResponse>({
    queryKey: ["market-trends", selectedSuburb],
    queryFn: () => apiFetch(`/market/trends${selectedSuburb ? `?suburb_code=${selectedSuburb}` : ""}`),
  });

  const trendsData = trends?.yearly_trends ?? [];
  const suburbOptions = suburbs?.results ?? [];

  const latestYear = trendsData.length > 0 ? trendsData[trendsData.length - 1] : null;
  const prevYear = trendsData.length > 1 ? trendsData[trendsData.length - 2] : null;
  const totalSales = trendsData.reduce((sum, y) => sum + y.sales_count, 0);

  const priceChange = latestYear?.avg_price && prevYear?.avg_price
    ? ((latestYear.avg_price - prevYear.avg_price) / prevYear.avg_price * 100).toFixed(1)
    : null;

  const salesChange = latestYear && prevYear && prevYear.sales_count > 0
    ? ((latestYear.sales_count - prevYear.sales_count) / prevYear.sales_count * 100).toFixed(1)
    : null;

  if (isLoading) {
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
        <select
          className="input-field w-48"
          value={selectedSuburb}
          onChange={(e) => setSelectedSuburb(e.target.value)}
        >
          <option value="">All Cape Town</option>
          {suburbOptions.map((s: { code: string; name: string }) => (
            <option key={s.code} value={s.code}>{s.name}</option>
          ))}
        </select>
      </div>

      {trendsData.length === 0 ? (
        <div className="glass-panel p-12 text-center">
          <TrendingUp className="w-12 h-12 text-surface-600 mx-auto mb-4" />
          <h3 className="text-lg font-medium text-surface-300 mb-2">No market data yet</h3>
          <p className="text-sm text-surface-500">Sales data will appear here once properties are imported.</p>
        </div>
      ) : (
        <>
          <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
            {[
              {
                label: "Median Price",
                value: latestYear?.median_price ? formatCurrency(latestYear.median_price) : "-",
                change: priceChange ? `${priceChange.startsWith("-") ? "" : "+"}${priceChange}%` : null,
                color: "text-brand-300",
              },
              {
                label: "Avg Price",
                value: latestYear?.avg_price ? formatCurrency(latestYear.avg_price) : "-",
                color: "text-emerald-300",
              },
              {
                label: "Sales Volume (Total)",
                value: totalSales.toLocaleString(),
                change: salesChange ? `${salesChange.startsWith("-") ? "" : "+"}${salesChange}%` : null,
                color: "text-violet-300",
              },
            ].map((stat) => (
              <div key={stat.label} className="stat-card">
                <p className="text-sm text-surface-400">{stat.label}</p>
                <p className={`text-xl font-bold mt-1 ${stat.color}`}>{stat.value}</p>
                {stat.change && (
                  <p className="text-xs text-emerald-400 mt-1">{stat.change} YoY</p>
                )}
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
                <AreaChart data={trendsData}>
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
                    contentStyle={tooltipContentStyle}
                    itemStyle={tooltipItemStyle}
                    labelStyle={tooltipLabelStyle}
                    formatter={(v: number) => [formatCurrency(v), "Median price"]}
                  />
                  <Area type="monotone" dataKey="median_price" name="Median price" stroke="#0ea5e9" fill="url(#priceGradient)" strokeWidth={2} />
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
                <AreaChart data={trendsData}>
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
                    contentStyle={tooltipContentStyle}
                    itemStyle={tooltipItemStyle}
                    labelStyle={tooltipLabelStyle}
                    formatter={(v: number) => [v.toLocaleString("en-ZA"), "Sales"]}
                  />
                  <Area type="monotone" dataKey="sales_count" name="Sales" stroke="#10b981" fill="url(#salesGradient)" strokeWidth={2} />
                </AreaChart>
              </ResponsiveContainer>
            </motion.div>
          </div>
        </>
      )}
    </div>
  );
}
