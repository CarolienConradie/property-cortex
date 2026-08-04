import { useEffect, useState } from "react";
import { motion } from "framer-motion";
import { TrendingUp, Users, Shield, MapPin, Star, Loader2 } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch, formatCurrency, formatNumber } from "@/lib/utils";
import WeatherWidget from "@/components/dashboard/WeatherWidget";
import {
  RadarChart,
  PolarGrid,
  PolarAngleAxis,
  PolarRadiusAxis,
  Radar,
  Tooltip,
  ResponsiveContainer,
} from "recharts";
import { tooltipContentStyle, tooltipItemStyle, tooltipLabelStyle } from "@/lib/chartTheme";

interface SuburbExplore {
  suburb: {
    code: string;
    name: string;
    population: number | null;
    avg_income: number | null;
    crime_index: number | null;
    walk_score: number | null;
    transit_score: number | null;
  };
  median_price: number | null;
  avg_price: number | null;
  total_properties: number;
  avg_bedrooms: number | null;
  avg_bathrooms: number | null;
  total_sales: number;
  crime_score: number;
  scores: {
    value: number;
    growth: number;
    safety: number;
    schools: number;
    transport: number;
    amenities: number;
  };
}

export default function SuburbExplorer() {
  const { data: suburbsList } = useQuery<{ results: Array<{ code: string; name: string }> }>({
    queryKey: ["suburbs-all"],
    queryFn: () => apiFetch("/suburbs/search?page_size=100"),
  });

  const suburbOptions = suburbsList?.results ?? [];
  const defaultCode = suburbOptions.length > 0 ? suburbOptions[0].code : "";

  const [selectedCode, setSelectedCode] = useState(defaultCode);

  const { data: explore, isLoading } = useQuery<SuburbExplore>({
    queryKey: ["suburb-explore", selectedCode],
    queryFn: () => apiFetch(`/suburbs/${selectedCode}/explore`),
    enabled: !!selectedCode,
  });

  useEffect(() => {
    if (defaultCode && !selectedCode) {
      setSelectedCode(defaultCode);
    }
  }, [defaultCode]);

  if (!selectedCode) {
    return (
      <div className="space-y-6 animate-fade-in">
        <h1 className="text-2xl font-bold text-white">Suburb Explorer</h1>
        <p className="text-surface-400 text-sm">No suburbs available yet.</p>
      </div>
    );
  }

  const suburb = explore?.suburb;
  const scores = explore?.scores;
  const radarData = scores
    ? [
        { metric: "Value", score: scores.value },
        { metric: "Growth", score: scores.growth },
        { metric: "Safety", score: scores.safety },
        { metric: "Schools", score: scores.schools },
        { metric: "Transport", score: scores.transport },
        { metric: "Amenities", score: scores.amenities },
      ]
    : [];

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">Suburb Explorer</h1>
          <p className="text-surface-400 text-sm mt-1">Deep dive into suburb-level intelligence</p>
        </div>
        <select
          className="input-field w-48"
          value={selectedCode}
          onChange={(e) => setSelectedCode(e.target.value)}
        >
          {suburbOptions.map((s: { code: string; name: string }) => (
            <option key={s.code} value={s.code}>{s.name}</option>
          ))}
        </select>
      </div>

      {isLoading ? (
        <div className="flex items-center justify-center py-12">
          <Loader2 className="w-6 h-6 text-brand-400 animate-spin" />
        </div>
      ) : explore ? (
        <>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-4 gap-4">
            {[
              { label: "Median Value", value: explore.median_price ? formatCurrency(explore.median_price) : "-", icon: TrendingUp },
              { label: "Population", value: suburb?.population ? formatNumber(suburb.population) : "-", icon: Users },
              { label: "Crime Index", value: suburb?.crime_index != null ? `${suburb.crime_index}/100` : "-", icon: Shield },
              { label: "Properties", value: explore.total_properties.toLocaleString(), icon: MapPin },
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
              {radarData.length > 0 ? (
                <ResponsiveContainer width="100%" height={300}>
                  <RadarChart data={radarData}>
                    <PolarGrid stroke="#334155" />
                    <PolarAngleAxis dataKey="metric" stroke="#94a3b8" fontSize={12} />
                    <PolarRadiusAxis angle={30} domain={[0, 100]} stroke="#334155" />
                    <Radar name="Score" dataKey="score" stroke="#0ea5e9" fill="#0ea5e9" fillOpacity={0.2} strokeWidth={2} />
                    <Tooltip
                      contentStyle={tooltipContentStyle}
                      itemStyle={tooltipItemStyle}
                      labelStyle={tooltipLabelStyle}
                      formatter={(v: number) => [`${v}/100`, "Score"]}
                    />
                  </RadarChart>
                </ResponsiveContainer>
              ) : (
                <p className="text-surface-500 text-sm">Score data unavailable.</p>
              )}
            </motion.div>

            <motion.div
              initial={{ opacity: 0, y: 20 }}
              animate={{ opacity: 1, y: 0 }}
              transition={{ delay: 0.5 }}
              className="glass-panel p-6"
            >
              <h2 className="text-lg font-semibold text-white mb-4">Key Stats</h2>
              <div className="space-y-4">
                <div className="flex items-center justify-between py-2 border-b border-surface-700/50">
                  <span className="text-sm text-surface-300">Avg Income</span>
                  <span className="text-sm font-mono text-white">
                    {suburb?.avg_income ? formatCurrency(suburb.avg_income) : "-"}
                  </span>
                </div>
                <div className="flex items-center justify-between py-2 border-b border-surface-700/50">
                  <span className="text-sm text-surface-300">Avg Bedrooms</span>
                  <span className="text-sm font-mono text-white">{explore.avg_bedrooms?.toFixed(1) ?? "-"}</span>
                </div>
                <div className="flex items-center justify-between py-2 border-b border-surface-700/50">
                  <span className="text-sm text-surface-300">Avg Bathrooms</span>
                  <span className="text-sm font-mono text-white">{explore.avg_bathrooms?.toFixed(1) ?? "-"}</span>
                </div>
                <div className="flex items-center justify-between py-2">
                  <span className="text-sm text-surface-300">Total Sales</span>
                  <span className="text-sm font-mono text-brand-300">{explore.total_sales.toLocaleString()}</span>
                </div>
              </div>
            </motion.div>
          </div>
        </>
      ) : null}

      {selectedCode ? (
        <motion.div
          initial={{ opacity: 0, y: 20 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ delay: 0.6 }}
          className="glass-panel p-6"
        >
          <WeatherWidget suburbCode={selectedCode} />
        </motion.div>
      ) : null}
    </div>
  );
}
