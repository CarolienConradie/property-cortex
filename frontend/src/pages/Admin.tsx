import { useState } from "react";
import { Database, RefreshCw, Brain, Info, CheckCircle2, AlertTriangle } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch, formatNumber } from "@/lib/utils";
import { COUNTRIES, type CountryCode } from "@/stores/useCountryStore";
import toast from "react-hot-toast";
import { TableSkeleton } from "@/components/ui/Skeleton";

function relativeTime(iso: string | null): string {
  if (!iso) return "—";
  const d = new Date(iso);
  const diff = (Date.now() - d.getTime()) / 1000;
  if (diff < 60) return "just now";
  if (diff < 3600) return `${Math.floor(diff / 60)}m ago`;
  if (diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
  if (diff < 604800) return `${Math.floor(diff / 86400)}d ago`;
  return d.toLocaleDateString("en-ZA");
}

interface PipelineInfo {
  available: string[];
  recent_runs: Array<{
    pipeline: string;
    success: boolean;
    records_processed: number;
    duration_seconds: number;
    error: string | null;
    timestamp: string;
  }>;
}

/**
 * One evaluation artifact, as `/admin/models` returns it.
 *
 * This is not a model registry — it is the report each country's harness writes
 * to data/models/. The endpoint deliberately returns the honest spatial-block
 * score and the flattering random-k-fold one together, so this card must show
 * both; an earlier version of this interface described a `ml_predictions` table
 * that no longer exists, and rendered nothing but em-dashes.
 */
interface ModelInfo {
  artifact: string;
  country: CountryCode;
  generated_at: string | null;
  training_rows: number | null;
  regions: number;
  r2_spatial_block: number | null;
  r2_random_kfold: number | null;
  r2_cross_region: number | null;
  r2_baseline_spatial_block: number | null;
  median_pct_error: number | null;
}

const r2 = (v: number | null) => (v == null ? "—" : v.toFixed(3));
const pct = (v: number | null) => (v == null ? "—" : `${(v * 100).toFixed(0)}%`);

interface DataSource {
  name: string;
  provider: string;
  table: string;
  // null when the table could not be read at all, which is not the same as
  // holding no rows — the backend used to report both as 0.
  records: number | null;
  last_updated: string | null;
}

interface LogEvent {
  timestamp: string;
  level: "info" | "success" | "warning";
  category: string;
  message: string;
}

export default function Admin() {
  const [activeTab, setActiveTab] = useState("etl");

  const { data: pipelineData, isLoading: pipelineLoading, refetch } = useQuery<PipelineInfo>({
    queryKey: ["admin-pipelines"],
    queryFn: () => apiFetch("/admin/pipelines"),
  });

  const { data: modelData, isLoading: modelsLoading } = useQuery<{ models: ModelInfo[] }>({
    queryKey: ["admin-models"],
    queryFn: () => apiFetch("/admin/models"),
    enabled: activeTab === "models",
  });

  const { data: sourceData, isLoading: sourcesLoading } = useQuery<{ sources: DataSource[] }>({
    queryKey: ["admin-data-sources"],
    queryFn: () => apiFetch("/admin/data-sources"),
    enabled: activeTab === "data",
  });

  const { data: logData, isLoading: logsLoading } = useQuery<{ events: LogEvent[] }>({
    queryKey: ["admin-logs"],
    queryFn: () => apiFetch("/admin/logs"),
    enabled: activeTab === "logs",
  });

  const tabs = [
    { id: "etl", label: "ETL Pipelines" },
    { id: "models", label: "Models" },
    { id: "data", label: "Data Sources" },
    { id: "logs", label: "System Logs" },
  ];

  const triggerRun = async (name: string) => {
    try {
      await apiFetch(`/admin/etl/trigger/${name}`, { method: "POST" });
      toast.success(`Pipeline "${name}" triggered`);
      refetch();
    } catch {
      toast.error(`Failed to trigger "${name}"`);
    }
  };

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">Admin</h1>
          <p className="text-surface-400 text-sm mt-1">System administration, ETL pipelines, and monitoring</p>
        </div>
      </div>

      <div className="flex gap-1 glass-panel p-1 w-fit">
        {tabs.map((tab) => (
          <button
            key={tab.id}
            onClick={() => setActiveTab(tab.id)}
            className={`px-4 py-2 rounded-lg text-sm font-medium transition-all ${
              activeTab === tab.id
                ? "bg-brand-600/20 text-brand-300"
                : "text-surface-400 hover:text-surface-200"
            }`}
          >
            {tab.label}
          </button>
        ))}
      </div>

      {activeTab === "etl" && (
        <div className="glass-panel overflow-hidden">
          <div className="p-4 border-b border-surface-700/50 flex items-center justify-between">
            <h2 className="text-lg font-semibold text-white flex items-center gap-2">
              <Database className="w-4 h-4 text-brand-400" />
              Data Pipelines
            </h2>
            <button
              onClick={() => triggerRun("all")}
              className="btn-secondary flex items-center gap-2 text-sm"
            >
              <RefreshCw className="w-3 h-3" />
              Refresh All
            </button>
          </div>

          {pipelineLoading ? (
            <TableSkeleton rows={5} />
          ) : (
            <table className="w-full">
              <thead>
                <tr className="border-b border-surface-700/50 bg-surface-800/50">
                  <th className="text-left p-4 text-sm font-medium text-surface-400">Pipeline</th>
                  <th className="text-left p-4 text-sm font-medium text-surface-400">Last Run</th>
                  <th className="text-left p-4 text-sm font-medium text-surface-400">Records</th>
                  <th className="text-left p-4 text-sm font-medium text-surface-400">Duration</th>
                  <th className="text-left p-4 text-sm font-medium text-surface-400">Status</th>
                  <th className="text-right p-4 text-sm font-medium text-surface-400">Actions</th>
                </tr>
              </thead>
              <tbody>
                {pipelineData?.available.map((name) => {
                  const run = pipelineData.recent_runs?.find((r) => r.pipeline === name);
                  return (
                    <tr key={name} className="border-b border-surface-700/50 hover:bg-surface-800/30">
                      <td className="p-4 text-sm text-white font-medium">{name}</td>
                      <td className="p-4 text-sm text-surface-300 font-mono">
                        {run ? new Date(run.timestamp).toLocaleDateString("en-ZA") : "-"}
                      </td>
                      <td className="p-4 text-sm text-surface-300">{run?.records_processed?.toLocaleString() ?? "-"}</td>
                      <td className="p-4 text-sm text-surface-300">
                        {run?.duration_seconds != null ? `${run.duration_seconds.toFixed(1)}s` : "-"}
                      </td>
                      <td className="p-4">
                        <span className={`flex items-center gap-1.5 text-xs font-medium ${
                          run?.success ? "text-emerald-300" : "text-surface-400"
                        }`}>
                          <span className={`w-1.5 h-1.5 rounded-full ${
                            run?.success ? "bg-emerald-400" : "bg-surface-500"
                          }`} />
                          {run?.success ? "Success" : run ? "Failed" : "Never run"}
                        </span>
                      </td>
                      <td className="p-4 text-right">
                        <button
                          onClick={() => triggerRun(name)}
                          className="btn-secondary text-xs px-3 py-1"
                        >
                          Run
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          )}
        </div>
      )}

      {activeTab === "models" && (
        <div className="space-y-4">
          {modelsLoading ? (
            <TableSkeleton rows={2} />
          ) : (modelData?.models.length ?? 0) === 0 ? (
            <div className="glass-panel p-6 text-surface-400">
              No evaluation report on disk. Generate one with{" "}
              <code className="font-mono text-surface-300">
                scripts/generate_evaluation_report.py --country ZA
              </code>
              .
            </div>
          ) : (
            modelData!.models.map((m) => {
              const meta = COUNTRIES[m.country];
              const beatsBaseline =
                m.r2_spatial_block != null &&
                m.r2_baseline_spatial_block != null &&
                m.r2_spatial_block > m.r2_baseline_spatial_block;
              return (
                <div key={m.artifact} className="glass-panel p-5">
                  <div className="flex items-start justify-between flex-wrap gap-3 mb-4">
                    <div className="flex items-center gap-3">
                      <div className="w-9 h-9 rounded-lg bg-brand-600/20 flex items-center justify-center">
                        <Brain className="w-4 h-4 text-brand-300" />
                      </div>
                      <div>
                        <p className="text-sm font-semibold text-white">
                          {meta ? `${meta.flag} ${meta.name}` : m.country}
                        </p>
                        <p className="text-xs text-surface-400 font-mono">{m.artifact}</p>
                      </div>
                    </div>
                    <span
                      className={`text-xs px-2 py-0.5 rounded-full ${
                        beatsBaseline
                          ? "bg-emerald-500/15 text-emerald-300"
                          : "bg-amber-500/15 text-amber-300"
                      }`}
                    >
                      {beatsBaseline ? "beats baseline" : "does not beat baseline"}
                    </span>
                  </div>
                  <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                    {[
                      {
                        label: "R² spatial block",
                        value: r2(m.r2_spatial_block),
                        note: "honest",
                        strong: true,
                      },
                      {
                        label: "R² random k-fold",
                        value: r2(m.r2_random_kfold),
                        note: "leaky split",
                        strong: false,
                      },
                      {
                        label: "R² cross-region",
                        value: r2(m.r2_cross_region),
                        note: `unseen ${meta?.regionLabel.toLowerCase() ?? "region"}`,
                        strong: false,
                      },
                      {
                        label: "Median error",
                        value: pct(m.median_pct_error),
                        note: "on held-out rows",
                        strong: true,
                      },
                    ].map((s) => (
                      <div key={s.label} className="bg-surface-800/40 rounded-lg p-3">
                        <p className="text-[11px] text-surface-400">{s.label}</p>
                        <p
                          className={`text-sm font-mono mt-0.5 ${
                            s.strong ? "text-white" : "text-surface-300"
                          }`}
                        >
                          {s.value}
                        </p>
                        <p className="text-[10px] text-surface-500 mt-0.5">{s.note}</p>
                      </div>
                    ))}
                  </div>
                  <div className="flex items-center gap-4 flex-wrap text-xs text-surface-500 mt-4">
                    <span>Generated {relativeTime(m.generated_at)}</span>
                    <span>
                      {m.training_rows != null ? formatNumber(m.training_rows) : "—"} rows across{" "}
                      {m.regions} {(meta?.regionLabelPlural ?? "regions").toLowerCase()}
                    </span>
                    <span>Cell-median baseline {r2(m.r2_baseline_spatial_block)}</span>
                  </div>
                </div>
              );
            })
          )}
        </div>
      )}

      {activeTab === "data" && (
        <div className="glass-panel overflow-hidden">
          {sourcesLoading ? (
            <div className="p-4">
              <TableSkeleton rows={6} />
            </div>
          ) : (
            <table className="w-full text-sm">
              <thead>
                <tr className="text-left text-xs text-surface-400 border-b border-surface-700/50">
                  <th className="p-4">Dataset</th>
                  <th className="p-4">Provider</th>
                  <th className="p-4 text-right">Records</th>
                  <th className="p-4">Updated</th>
                  <th className="p-4">Status</th>
                </tr>
              </thead>
              <tbody>
                {sourceData?.sources.map((s) => (
                  <tr key={s.table} className="border-b border-surface-800/50 hover:bg-surface-800/30">
                    <td className="p-4 text-surface-200 font-medium">{s.name}</td>
                    <td className="p-4 text-surface-400">{s.provider}</td>
                    <td className="p-4 text-right font-mono text-surface-200">
                      {s.records == null ? (
                        <span className="text-amber-300" title="This table could not be read">
                          unavailable
                        </span>
                      ) : (
                        formatNumber(s.records)
                      )}
                    </td>
                    <td className="p-4 text-surface-400">{relativeTime(s.last_updated)}</td>
                    <td className="p-4">
                      {/* Derived from the row count rather than read from the
                          response: /admin/data-sources returns no status field,
                          so this column rendered the string "undefined" in an
                          grey pill for every source. */}
                      <span
                        className={`text-xs px-2 py-0.5 rounded-full ${
                          s.records == null
                            ? "bg-amber-500/15 text-amber-300"
                            : s.records > 0
                              ? "bg-emerald-500/15 text-emerald-300"
                              : "bg-surface-700 text-surface-400"
                        }`}
                      >
                        {s.records == null ? "unreadable" : s.records > 0 ? "populated" : "empty"}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
        </div>
      )}

      {activeTab === "logs" && (
        <div className="glass-panel p-4">
          {logsLoading ? (
            <TableSkeleton rows={8} />
          ) : (logData?.events.length ?? 0) === 0 ? (
            <p className="text-surface-400 p-2">No recent activity.</p>
          ) : (
            <div className="space-y-1 font-mono text-xs">
              {logData!.events.map((e, i) => {
                const Icon =
                  e.level === "success" ? CheckCircle2 : e.level === "warning" ? AlertTriangle : Info;
                const color =
                  e.level === "success"
                    ? "text-emerald-400"
                    : e.level === "warning"
                      ? "text-amber-400"
                      : "text-brand-300";
                return (
                  <div
                    key={i}
                    className="flex items-start gap-3 px-2 py-1.5 rounded hover:bg-surface-800/40"
                  >
                    <Icon className={`w-3.5 h-3.5 mt-0.5 shrink-0 ${color}`} />
                    <span className="text-surface-500 shrink-0 w-28">{relativeTime(e.timestamp)}</span>
                    <span className="text-surface-500 shrink-0 w-24">[{e.category}]</span>
                    <span className="text-surface-200">{e.message}</span>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
