import { useState, useEffect } from "react";
import { Database, RefreshCw, BarChart3 } from "lucide-react";
import toast from "react-hot-toast";
import { TableSkeleton, PageHeaderSkeleton } from "@/components/ui/Skeleton";

export default function Admin() {
  const [activeTab, setActiveTab] = useState("etl");
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    const timer = setTimeout(() => setLoading(false), 600);
    return () => clearTimeout(timer);
  }, [activeTab]);

  const tabs = [
    { id: "etl", label: "ETL Pipelines" },
    { id: "models", label: "Models" },
    { id: "data", label: "Data Sources" },
    { id: "logs", label: "System Logs" },
  ];

  const pipelines = [
    { name: "Valuation Rolls", status: "idle", lastRun: "2026-07-28", schedule: "Weekly" },
    { name: "OSM Import", status: "idle", lastRun: "2026-07-29", schedule: "Daily" },
    { name: "Crime Statistics", status: "idle", lastRun: "2026-07-25", schedule: "Quarterly" },
    { name: "Economic Indicators", status: "running", lastRun: "2026-07-29", schedule: "Daily" },
    { name: "Census Data", status: "idle", lastRun: "2024-09-01", schedule: "Ad-hoc" },
  ];

  if (loading) {
    return (
      <div className="space-y-6 animate-fade-in">
        <PageHeaderSkeleton />
        <div className="h-9 w-80 bg-surface-800/50 rounded-lg animate-pulse" />
        <TableSkeleton rows={5} />
      </div>
    );
  }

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
              onClick={() => {
                toast.success("Pipeline refresh triggered");
                setLoading(true);
                setTimeout(() => setLoading(false), 1000);
              }}
              className="btn-secondary flex items-center gap-2 text-sm"
            >
              <RefreshCw className="w-3 h-3" />
              Refresh All
            </button>
          </div>
          <table className="w-full">
            <thead>
              <tr className="border-b border-surface-700/50 bg-surface-800/50">
                <th className="text-left p-4 text-sm font-medium text-surface-400">Pipeline</th>
                <th className="text-left p-4 text-sm font-medium text-surface-400">Status</th>
                <th className="text-left p-4 text-sm font-medium text-surface-400">Last Run</th>
                <th className="text-left p-4 text-sm font-medium text-surface-400">Schedule</th>
                <th className="text-right p-4 text-sm font-medium text-surface-400">Actions</th>
              </tr>
            </thead>
            <tbody>
              {pipelines.map((pipeline) => (
                <tr key={pipeline.name} className="border-b border-surface-700/50 hover:bg-surface-800/30">
                  <td className="p-4 text-sm text-white">{pipeline.name}</td>
                  <td className="p-4">
                    <span className={`flex items-center gap-1.5 text-xs font-medium ${
                      pipeline.status === "running" ? "text-emerald-300" : "text-surface-400"
                    }`}>
                      <span className={`w-1.5 h-1.5 rounded-full ${
                        pipeline.status === "running" ? "bg-emerald-400 animate-pulse" : "bg-surface-500"
                      }`} />
                      {pipeline.status === "running" ? "Running" : "Idle"}
                    </span>
                  </td>
                  <td className="p-4 text-sm text-surface-300 font-mono">{pipeline.lastRun}</td>
                  <td className="p-4 text-sm text-surface-300">{pipeline.schedule}</td>
                  <td className="p-4 text-right">
                    <button className="btn-secondary text-xs px-3 py-1">Run</button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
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
