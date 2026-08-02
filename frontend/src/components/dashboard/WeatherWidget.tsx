import { motion } from "framer-motion";
import { Cloud, Droplets, Gauge, Loader2, Thermometer, Wind } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import {
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { apiFetch } from "@/lib/utils";
import type {
  WeatherOverview,
  SuburbWeatherDetail,
  WeatherRecord,
} from "@/types/weather";
import { windDirectionLabel } from "@/types/weather";

function windColor(score: number | null): string {
  if (score == null) return "text-surface-400";
  if (score >= 80) return "text-red-400";
  if (score >= 65) return "text-amber-400";
  if (score >= 50) return "text-emerald-400";
  return "text-brand-400";
}

function tempLabel(record: WeatherRecord | null | undefined): string {
  if (!record || record.temp_max_c == null) return "-";
  return `${Math.round(record.temp_max_c)}°`;
}

function windLabel(record: WeatherRecord | null | undefined): string {
  if (!record || record.wind_speed_max_kmh == null) return "-";
  return `${Math.round(record.wind_speed_max_kmh)} km/h`;
}

function ConditionIcon({ record }: { record: WeatherRecord | null }) {
  const precip = record?.precipitation_mm ?? 0;
  if (precip > 5) return <Droplets className="w-4 h-4 text-sky-400" />;
  return <Cloud className="w-4 h-4 text-surface-400" />;
}

function SuburbCard({
  suburb,
  wind,
  current,
  index,
}: {
  suburb: { code: string; name: string };
  wind: number | null;
  current: WeatherRecord | null;
  index: number;
}) {
  return (
    <motion.div
      initial={{ opacity: 0, y: 20 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ delay: index * 0.05 }}
      className="glass-panel p-4"
    >
      <div className="flex items-center justify-between mb-3">
        <div className="flex items-center gap-2">
          <ConditionIcon record={current} />
          <span className="text-sm font-semibold text-white">{suburb.name}</span>
        </div>
        <span className={`text-xs font-mono ${windColor(wind)}`}>
          {wind != null ? `${wind}/100` : "-"}
        </span>
      </div>
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-1.5 text-xs text-surface-400">
          <Thermometer className="w-3 h-3" />
          <span>{tempLabel(current)}</span>
        </div>
        <div className="flex items-center gap-1.5 text-xs text-surface-400">
          <Wind className="w-3 h-3" />
          <span>{windLabel(current)}</span>
        </div>
      </div>
    </motion.div>
  );
}

export default function WeatherWidget({ suburbCode }: { suburbCode?: string }) {
  const overview = useQuery<WeatherOverview>({
    queryKey: ["weather-overview"],
    queryFn: () => apiFetch("/weather"),
    enabled: !suburbCode,
    refetchInterval: 300_000,
  });

  const detail = useQuery<SuburbWeatherDetail>({
    queryKey: ["weather-detail", suburbCode],
    queryFn: () => apiFetch(`/weather/${suburbCode}?days=14`),
    enabled: !!suburbCode,
    refetchInterval: 300_000,
  });

  const loading = suburbCode ? detail.isLoading : overview.isLoading;
  const windScore = suburbCode ? detail.data?.wind_score : null;
  const current = suburbCode ? detail.data?.current : null;

  if (loading) {
    return (
      <div className="glass-panel p-6 flex items-center justify-center gap-2 text-surface-400 text-sm">
        <Loader2 className="w-4 h-4 animate-spin" />
        Loading weather data...
      </div>
    );
  }

  return (
    <div className="space-y-3">
      <div className="flex items-center gap-2">
        <Gauge className="w-4 h-4 text-brand-400" />
        <h2 className="text-lg font-semibold text-white">
          {suburbCode ? `Weather & Wind — ${detail.data?.suburb.name ?? ""}` : "Weather & Wind"}
        </h2>
      </div>

      {suburbCode && windScore ? (
        <div className="space-y-3">
          <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
            <div className="glass-panel p-4">
              <p className="text-xs text-surface-400 mb-1">Windiness Score</p>
              <p className={`text-2xl font-bold ${windColor(windScore.windiness_score)}`}>
                {windScore.windiness_score ?? "-"}
              </p>
            </div>
            <div className="glass-panel p-4">
              <p className="text-xs text-surface-400 mb-1">Wind Speed @100m</p>
              <p className="text-2xl font-bold text-white">
                {windScore.mean_wind_speed_100m != null ? `${windScore.mean_wind_speed_100m.toFixed(1)} m/s` : "-"}
              </p>
            </div>
            <div className="glass-panel p-4">
              <p className="text-xs text-surface-400 mb-1">Dominant Direction</p>
              <p className="text-2xl font-bold text-white">
                {windDirectionLabel(windScore.dominant_direction_deg)}
              </p>
            </div>
            <div className="glass-panel p-4">
              <p className="text-xs text-surface-400 mb-1">Peak Wind Month</p>
              <p className="text-2xl font-bold text-white">{windScore.peak_wind_month ?? "-"}</p>
            </div>
          </div>
          <div className="glass-panel p-4">
            <p className="text-xs text-surface-400 mb-1">Windy Months</p>
            <div className="flex flex-wrap gap-1.5">
              {(windScore.windy_months ?? []).map((m) => (
                <span key={m} className="px-2 py-0.5 rounded bg-brand-500/15 text-brand-300 text-xs font-mono">
                  {m}
                </span>
              ))}
            </div>
            {windScore.source && (
              <p className="text-xs text-surface-500 mt-2">Source: {windScore.source}</p>
            )}
          </div>
          <div className="glass-panel p-4">
            <p className="text-xs text-surface-400 mb-3">Last 14 Days — Temp & Wind</p>
            <ResponsiveContainer width="100%" height={220}>
              <LineChart
                data={(detail.data?.history ?? []).map((r) => ({
                  day: r.recorded_at.slice(5),
                  temp: r.temp_max_c,
                  wind: r.wind_speed_max_kmh,
                }))}
                margin={{ top: 5, right: 10, bottom: 0, left: -20 }}
              >
                <XAxis dataKey="day" stroke="#64748b" fontSize={10} tickLine={false} />
                <YAxis yAxisId="temp" stroke="#64748b" fontSize={10} tickLine={false} />
                <YAxis yAxisId="wind" orientation="right" stroke="#64748b" fontSize={10} tickLine={false} />
                <Tooltip
                  contentStyle={{
                    background: "#0f172a",
                    border: "1px solid #334155",
                    borderRadius: 8,
                    fontSize: 12,
                  }}
                  labelStyle={{ color: "#94a3b8" }}
                />
                <Line yAxisId="temp" type="monotone" dataKey="temp" stroke="#0ea5e9" strokeWidth={2} dot={false} name="Temp °C" />
                <Line yAxisId="wind" type="monotone" dataKey="wind" stroke="#f59e0b" strokeWidth={2} dot={false} name="Wind km/h" />
              </LineChart>
            </ResponsiveContainer>
          </div>
        </div>
      ) : null}

      {suburbCode ? (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          <div className="glass-panel p-4">
            <div className="flex items-center gap-1.5 text-xs text-surface-400 mb-1">
              <Thermometer className="w-3 h-3" /> Latest Day
            </div>
            <p className="text-lg font-bold text-white">{tempLabel(current)}</p>
            {current?.recorded_at && (
              <p className="text-xs text-surface-500 mt-1">{current.recorded_at}</p>
            )}
          </div>
          <div className="glass-panel p-4">
            <div className="flex items-center gap-1.5 text-xs text-surface-400 mb-1">
              <Wind className="w-3 h-3" /> Max Wind
            </div>
            <p className="text-lg font-bold text-white">{windLabel(current)}</p>
            {current?.wind_direction_deg != null && (
              <p className="text-xs text-surface-500 mt-1">
                {windDirectionLabel(current.wind_direction_deg)}
              </p>
            )}
          </div>
          <div className="glass-panel p-4">
            <div className="flex items-center gap-1.5 text-xs text-surface-400 mb-1">
              <Wind className="w-3 h-3" /> Wind Gusts
            </div>
            <p className="text-lg font-bold text-white">
              {current?.wind_gust_max_kmh != null ? `${Math.round(current.wind_gust_max_kmh)} km/h` : "-"}
            </p>
          </div>
          <div className="glass-panel p-4">
            <div className="flex items-center gap-1.5 text-xs text-surface-400 mb-1">
              <Droplets className="w-3 h-3" /> Precipitation
            </div>
            <p className="text-lg font-bold text-white">
              {current?.precipitation_mm != null ? `${current.precipitation_mm.toFixed(1)} mm` : "-"}
            </p>
          </div>
        </div>
      ) : (
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
          {(overview.data?.suburbs ?? []).map((s, i) => (
            <SuburbCard
              key={s.suburb.code}
              suburb={s.suburb}
              wind={s.wind_score?.windiness_score ?? null}
              current={s.current}
              index={i}
            />
          ))}
        </div>
      )}
    </div>
  );
}
