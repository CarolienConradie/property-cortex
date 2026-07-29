import { motion } from "framer-motion";
import { Building2, TrendingUp, Users, Shield, MapPin, Star } from "lucide-react";
import { formatCurrency, formatNumber } from "@/lib/utils";
import {
  RadarChart,
  PolarGrid,
  PolarAngleAxis,
  PolarRadiusAxis,
  Radar,
  ResponsiveContainer,
} from "recharts";

const radarData = [
  { metric: "Value", score: 85 },
  { metric: "Growth", score: 72 },
  { metric: "Safety", score: 68 },
  { metric: "Schools", score: 90 },
  { metric: "Transport", score: 55 },
  { metric: "Amenities", score: 78 },
];

export default function SuburbExplorer() {
  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">Suburb Explorer</h1>
          <p className="text-surface-400 text-sm mt-1">Deep dive into suburb-level intelligence</p>
        </div>
        <select className="input-field w-48">
          <option>Claremont</option>
          <option>Durbanville</option>
          <option>Sea Point</option>
          <option>Rondebosch</option>
          <option>Stellenbosch</option>
        </select>
      </div>

      <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          { label: "Median Value", value: formatCurrency(2850000), icon: TrendingUp, change: "+7.1%" },
          { label: "Population", value: formatNumber(14500), icon: Users, change: "+2.3%" },
          { label: "Crime Index", value: "3.2/10", icon: Shield, change: "-5.1%" },
          { label: "Walk Score", value: "85/100", icon: MapPin, change: "+0.8%" },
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
              <stat.icon className="w-4 h-4 text-surface-400" />
            </div>
            <p className="text-xl font-bold text-white">{stat.value}</p>
            <p className="text-xs text-emerald-400 mt-1">{stat.change}</p>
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
          <h2 className="text-lg font-semibold text-white mb-4 flex items-center gap-2">
            <Star className="w-4 h-4 text-brand-400" />
            Suburb Scorecard
          </h2>
          <ResponsiveContainer width="100%" height={300}>
            <RadarChart data={radarData}>
              <PolarGrid stroke="#334155" />
              <PolarAngleAxis dataKey="metric" stroke="#94a3b8" fontSize={12} />
              <PolarRadiusAxis angle={30} domain={[0, 100]} stroke="#334155" />
              <Radar name="Score" dataKey="score" stroke="#0ea5e9" fill="#0ea5e9" fillOpacity={0.2} strokeWidth={2} />
            </RadarChart>
          </ResponsiveContainer>
        </motion.div>

        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.5 }}
          className="glass-panel p-6"
        >
          <h2 className="text-lg font-semibold text-white mb-4">Key Insights</h2>
          <div className="space-y-4">
            <div className="p-3 bg-emerald-500/10 border border-emerald-500/20 rounded-lg">
              <p className="text-sm font-medium text-emerald-300">Strong Investment Potential</p>
              <p className="text-xs text-surface-400 mt-1">
                Above-average appreciation with low crime index makes this a prime target for long-term investment.
              </p>
            </div>
            <div className="p-3 bg-amber-500/10 border border-amber-500/20 rounded-lg">
              <p className="text-sm font-medium text-amber-300">Transport Score Needs Improvement</p>
              <p className="text-xs text-surface-400 mt-1">
                Limited public transport options. Car-dependent suburb with below-average transit connectivity.
              </p>
            </div>
            <div className="p-3 bg-brand-500/10 border border-brand-500/20 rounded-lg">
              <p className="text-sm font-medium text-brand-300">Premium Education Hub</p>
              <p className="text-xs text-surface-400 mt-1">
                Highest school density in the metro area. Top-performing schools drive property demand.
              </p>
            </div>
          </div>
        </motion.div>
      </div>
    </div>
  );
}
