import { useState } from "react";
import { Database, RefreshCw } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch } from "@/lib/utils";
import toast from "react-hot-toast";
import { TableSkeleton } from "@/components/ui/Skeleton";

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

export default function Admin() {
  const [activeTab, setActiveTab] = useState("etl");

  const { data: pipelineData, isLoading: pipelineLoading, refetch } = useQuery<PipelineInfo>({
    queryKey: ["admin-pipelines"],
    queryFn: () => apiFetch("/admin/pipelines"),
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

      {activeTab === "data" && (
        <div className="glass-panel p-6">
          <p className="text-surface-400">Data source configuration and status coming soon.</p>
        </div>
      )}

      {activeTab === "models" && (
        <div className="glass-panel p-6">
          <p className="text-surface-400">Model management interface coming soon.</p>
        </div>
      )}

      {activeTab === "logs" && (
        <div className="glass-panel p-6">
          <p className="text-surface-400">System logs and monitoring coming soon.</p>
        </div>
      )}
    </div>
  );
}
