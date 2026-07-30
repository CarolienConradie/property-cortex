import { motion } from "framer-motion";
import {
  TrendingUp,
  Home as HomeIcon,
  Map,
  DollarSign,
  Shield,
  Activity,
  ArrowUpRight,
  ArrowDownRight,
} from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch, formatCurrency } from "@/lib/utils";
import { useAuthStore } from "@/stores/useAuthStore";
import { StatsGridSkeleton, GlassPanelSkeleton } from "@/components/ui/Skeleton";

interface AdminStats {
  total_properties: number;
  total_suburbs: number;
  total_sales: number;
  total_predictions: number;
}

export default function Home() {
  const isAuthenticated = useAuthStore((s) => s.isAuthenticated);
  const { data: stats, isLoading } = useQuery<AdminStats>({
    queryKey: ["admin-stats"],
    queryFn: () => apiFetch("/admin/stats"),
    enabled: isAuthenticated,
    refetchInterval: isAuthenticated ? 60_000 : undefined,
  });

  const statCards = [
    {
      label: "Properties Tracked",
      value: stats?.total_properties ?? 0,
      icon: HomeIcon,
      change: "+12.5%",
      trend: "up",
      color: "from-brand-500/20 to-brand-600/10",
    },
    {
      label: "Suburbs Analyzed",
      value: stats?.total_suburbs ?? 0,
      icon: Map,
      change: "+3.2%",
      trend: "up",
      color: "from-emerald-500/20 to-emerald-600/10",
    },
    {
      label: "Sales Recorded",
      value: stats?.total_sales ?? 0,
      icon: DollarSign,
      change: "-2.1%",
      trend: "down",
      color: "from-amber-500/20 to-amber-600/10",
    },
    {
      label: "ML Predictions",
      value: stats?.total_predictions ?? 0,
      icon: TrendingUp,
      change: "+28.3%",
      trend: "up",
      color: "from-violet-500/20 to-violet-600/10",
    },
  ];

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
                  <span
                    className={`flex items-center gap-1 text-xs font-medium ${
                      card.trend === "up" ? "text-emerald-400" : "text-red-400"
                    }`}
                  >
                    {card.trend === "up" ? (
                      <ArrowUpRight className="w-3 h-3" />
                    ) : (
                      <ArrowDownRight className="w-3 h-3" />
                    )}
                    {card.change}
                  </span>
                </div>
                <p className="text-2xl font-bold text-white">
                  {typeof card.value === "number" ? formatCurrency(card.value) : "-"}
                </p>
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
              <div className="space-y-4">
                <div className="flex items-center justify-between py-2 border-b border-surface-700/50">
                  <span className="text-sm text-surface-300">SARB Repo Rate</span>
                  <span className="text-sm font-mono text-brand-300">8.25%</span>
                </div>
                <div className="flex items-center justify-between py-2 border-b border-surface-700/50">
                  <span className="text-sm text-surface-300">Prime Lending Rate</span>
                  <span className="text-sm font-mono text-brand-300">11.75%</span>
                </div>
                <div className="flex items-center justify-between py-2 border-b border-surface-700/50">
                  <span className="text-sm text-surface-300">CPI Inflation (YoY)</span>
                  <span className="text-sm font-mono text-amber-300">5.2%</span>
                </div>
                <div className="flex items-center justify-between py-2">
                  <span className="text-sm text-surface-300">Average Bond Rate</span>
                  <span className="text-sm font-mono text-brand-300">11.50%</span>
                </div>
              </div>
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
                  <span className="text-sm font-mono text-white">R 1,850,000</span>
                </div>
                <div className="flex items-center justify-between py-2 border-b border-surface-700/50">
                  <span className="text-sm text-surface-300">Average Rental Yield</span>
                  <span className="text-sm font-mono text-emerald-400">5.8%</span>
                </div>
                <div className="flex items-center justify-between py-2 border-b border-surface-700/50">
                  <span className="text-sm text-surface-300">YoY Appreciation</span>
                  <span className="text-sm font-mono text-emerald-400">+6.2%</span>
                </div>
                <div className="flex items-center justify-between py-2">
                  <span className="text-sm text-surface-300">Most Active Suburb</span>
                  <span className="text-sm font-mono text-brand-300">Claremont</span>
                </div>
              </div>
            </motion.div>
          </>
        )}
      </div>
    </div>
  );
}
