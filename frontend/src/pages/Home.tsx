import { motion } from "framer-motion";
import {
  TrendingUp,
  Home as HomeIcon,
  Map,
  DollarSign,
  Activity,
} from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch, formatCurrency } from "@/lib/utils";
import { StatsGridSkeleton, GlassPanelSkeleton } from "@/components/ui/Skeleton";
import WeatherWidget from "@/components/dashboard/WeatherWidget";

interface AdminStats {
  total_properties: number;
  total_suburbs: number;
  total_sales: number;
  total_predictions: number;
}

interface MarketOverview {
  economic_indicators: Record<string, { value: number; date: string }>;
  metro_highlights: {
    median_sale_price: number | null;
    avg_sale_price: number | null;
    total_sales_last_year: number;
    most_active_suburb: string | null;
    avg_listing_price: number | null;
  };
}

const indicatorLabels: Record<string, string> = {
  REPO: "SARB Repo Rate",
  PRIME: "Prime Lending Rate",
  CPI: "CPI Inflation (YoY)",
  PROP_INDEX: "Property Index",
  GDP_GR: "GDP Growth",
  UNEMP: "Unemployment Rate",
  CONS_CONF: "Consumer Confidence",
};

export default function Home() {
  const { data: stats, isLoading: statsLoading } = useQuery<AdminStats>({
    queryKey: ["admin-stats"],
    queryFn: () => apiFetch("/admin/stats"),
    refetchInterval: 60_000,
  });

  const { data: overview, isLoading: overviewLoading } = useQuery<MarketOverview>({
    queryKey: ["market-overview"],
    queryFn: () => apiFetch("/market/overview"),
    refetchInterval: 300_000,
  });

  const isLoading = statsLoading || overviewLoading;

  const statCards = [
    {
      label: "Properties Tracked",
      value: stats?.total_properties ?? 0,
      icon: HomeIcon,
      color: "from-brand-500/20 to-brand-600/10",
    },
    {
      label: "Suburbs Analyzed",
      value: stats?.total_suburbs ?? 0,
      icon: Map,
      color: "from-emerald-500/20 to-emerald-600/10",
    },
    {
      label: "Sales Recorded",
      value: stats?.total_sales ?? 0,
      icon: DollarSign,
      color: "from-amber-500/20 to-amber-600/10",
    },
    {
      label: "ML Predictions",
      value: stats?.total_predictions ?? 0,
      icon: TrendingUp,
      color: "from-violet-500/20 to-violet-600/10",
    },
  ];

  const indicators = overview?.economic_indicators ?? {};
  const metro = overview?.metro_highlights ?? {
    median_sale_price: null,
    avg_sale_price: null,
    total_sales_last_year: 0,
    most_active_suburb: null,
    avg_listing_price: null,
  };

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold gradient-text">Property Intelligence Dashboard</h1>
          <p className="text-surface-400 text-sm mt-1">
            South Africa's most advanced property analytics platform
          </p>
        </div>
        <div className="flex items-center gap-2 text-xs text-surface-400">
          <Activity className="w-3 h-3" />
          <span>Last updated: {new Date().toLocaleDateString("en-ZA")}</span>
        </div>
      </div>

      {isLoading ? (
        <StatsGridSkeleton count={4} />
      ) : (
        <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
          {statCards.map((card, i) => (
            <motion.div
              key={card.label}
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: i * 0.1 }}
              className="stat-card relative overflow-hidden"
            >
              <div className={`absolute inset-0 bg-gradient-to-br ${card.color} opacity-50`} />
              <div className="relative">
                <div className="flex items-center justify-between mb-3">
                  <div className="p-2 rounded-lg bg-surface-800/50">
                    <card.icon className="w-4 h-4 text-surface-300" />
                  </div>
                </div>
                <p className="text-2xl font-bold text-white">{card.value.toLocaleString()}</p>
                <p className="text-xs text-surface-400 mt-1">{card.label}</p>
              </div>
            </motion.div>
          ))}
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {isLoading ? (
          <>
            <GlassPanelSkeleton />
            <GlassPanelSkeleton />
          </>
        ) : (
          <>
            <motion.div
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.4 }}
              className="glass-panel p-6"
            >
              <h2 className="text-lg font-semibold text-white mb-4">Market Overview</h2>
              {Object.keys(indicators).length > 0 ? (
                <div className="space-y-4">
                  {["REPO", "PRIME", "CPI", "PROP_INDEX", "GDP_GR"].map((code) => {
                    const ind = indicators[code];
                    if (!ind) return null;
                    return (
                      <div key={code} className="flex items-center justify-between py-2 border-b border-surface-700/50 last:border-0">
                        <span className="text-sm text-surface-300">{indicatorLabels[code] || code}</span>
                        <span className={`text-sm font-mono ${code === "CPI" ? "text-amber-300" : "text-brand-300"}`}>
                          {ind.value}%
                        </span>
                      </div>
                    );
                  })}
                </div>
              ) : (
                <p className="text-surface-500 text-sm">No economic data loaded yet.</p>
              )}
            </motion.div>

            <motion.div
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.5 }}
              className="glass-panel p-6"
            >
              <h2 className="text-lg font-semibold text-white mb-4">Cape Metro Highlights</h2>
              <div className="space-y-4">
                <div className="flex items-center justify-between py-2 border-b border-surface-700/50">
                  <span className="text-sm text-surface-300">Median Property Price</span>
                  <span className="text-sm font-mono text-white">
                    {metro.median_sale_price ? formatCurrency(metro.median_sale_price) : "-"}
                  </span>
                </div>
                <div className="flex items-center justify-between py-2 border-b border-surface-700/50">
                  <span className="text-sm text-surface-300">Average Listing Price</span>
                  <span className="text-sm font-mono text-emerald-400">
                    {metro.avg_listing_price ? formatCurrency(metro.avg_listing_price) : "-"}
                  </span>
                </div>
                <div className="flex items-center justify-between py-2 border-b border-surface-700/50">
                  <span className="text-sm text-surface-300">Sales (Last 12 Months)</span>
                  <span className="text-sm font-mono text-white">{metro.total_sales_last_year ?? 0}</span>
                </div>
                <div className="flex items-center justify-between py-2">
                  <span className="text-sm text-surface-300">Most Active Suburb</span>
                  <span className="text-sm font-mono text-brand-300">{metro.most_active_suburb || "-"}</span>
                </div>
              </div>
            </motion.div>
          </>
        )}
      </div>

      <motion.div
        initial={{ opacity: 0, y: 20 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ delay: 0.6 }}
        className="glass-panel p-6"
      >
        <WeatherWidget />
      </motion.div>
    </div>
  );
}
