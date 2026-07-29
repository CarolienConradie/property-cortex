import { useState } from "react";
import { useQuery, useMutation, useQueryClient } from "@tanstack/react-query";
import {
  Shield,
  ShieldCheck,
  ShieldX,
  Activity,
  RefreshCw,
  AlertTriangle,
  CheckCircle2,
  XCircle,
  FileText,
  Clock,
  Percent,
  List,
  BarChart3,
  ExternalLink,
} from "lucide-react";
import { apiFetch } from "@/lib/utils";
import { StatCardSkeleton, ChartSkeleton, TableSkeleton } from "@/components/ui/Skeleton";

interface QualityRun {
  id: string;
  suite_name: string;
  pipeline_name: string | null;
  status: string;
  total_expectations: number;
  successful: number;
  failed: number;
  success_percent: number;
  run_started_at: string;
  run_completed_at: string | null;
  batch_id: string | null;
  created_at: string;
}

interface QualitySummary {
  total_runs: number;
  passed_runs: number;
  failed_runs: number;
  overall_success_rate: number;
  recent_runs: Array<{
    id: string;
    suite_name: string;
    status: string;
    success_percent: number;
    created_at: string;
  }>;
  suite_stats: Array<{
    suite_name: string;
    total_runs: number;
    total_passed: number;
    total_failed: number;
    avg_success_rate: number;
  }>;
}

interface RunDetail {
  id: string;
  suite_name: string;
  status: string;
  total_expectations: number;
  successful: number;
  failed: number;
  success_percent: number;
  run_started_at: string;
  created_at: string;
  expectations: Array<{
    id: string;
    expectation_type: string;
    column: string | null;
    success: boolean;
    unexpected_count: number | null;
    unexpected_percent: number | null;
    partial_unexpected_list: string[] | null;
  }>;
}

const statusColor = (status: string) => {
  switch (status) {
    case "passed":
      return "text-emerald-400 bg-emerald-500/10 border-emerald-500/30";
    case "failed":
      return "text-red-400 bg-red-500/10 border-red-500/30";
    default:
      return "text-yellow-400 bg-yellow-500/10 border-yellow-500/30";
  }
};

const statusIcon = (status: string) => {
  switch (status) {
    case "passed":
      return <CheckCircle2 className="w-4 h-4" />;
    case "failed":
      return <XCircle className="w-4 h-4" />;
    default:
      return <AlertTriangle className="w-4 h-4" />;
  }
};

function formatExpectationType(type: string) {
  return type
    .replace("expect_column_", "")
    .replace(/_/g, " ")
    .replace(/\b\w/g, (c) => c.toUpperCase());
}

export default function DataQuality() {
  const queryClient = useQueryClient();
  const [selectedRunId, setSelectedRunId] = useState<string | null>(null);
  const [activeSuite, setActiveSuite] = useState<string>("all");

  const { data: summary, isLoading: summaryLoading } = useQuery<QualitySummary>({
    queryKey: ["data-quality-summary"],
    queryFn: () => apiFetch<QualitySummary>("/api/v1/data-quality/summary"),
    refetchInterval: 60_000,
  });

  const { data: runs, isLoading: runsLoading } = useQuery<QualityRun[]>({
    queryKey: ["data-quality-runs", activeSuite],
    queryFn: () => {
      const params = activeSuite !== "all" ? `?suite=${activeSuite}` : "";
      return apiFetch<QualityRun[]>(`/api/v1/data-quality/runs${params}`);
    },
    refetchInterval: 30_000,
  });

  const { data: suites } = useQuery<string[]>({
    queryKey: ["data-quality-suites"],
    queryFn: () =>
      apiFetch<{ suites: string[] }>("/api/v1/data-quality/suites").then((r) => r.suites),
  });

  const { data: runDetail, isLoading: detailLoading } = useQuery<RunDetail>({
    queryKey: ["data-quality-run", selectedRunId],
    queryFn: () => apiFetch<RunDetail>(`/api/v1/data-quality/runs/${selectedRunId}`),
    enabled: !!selectedRunId,
  });

  const runAllMutation = useMutation({
    mutationFn: () =>
      apiFetch<{ status: string }>("/api/v1/admin/etl/trigger/data_quality", {
        method: "POST",
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["data-quality-runs"] });
      queryClient.invalidateQueries({ queryKey: ["data-quality-summary"] });
    },
  });

  const runSuiteMutation = useMutation({
    mutationFn: (suite: string) =>
      apiFetch<{ status: string }>(`/api/v1/data-quality/validate/${suite}`, {
        method: "POST",
      }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["data-quality-runs"] });
      queryClient.invalidateQueries({ queryKey: ["data-quality-summary"] });
    },
  });

  return (
    <div className="min-h-screen bg-surface-900 text-surface-100 p-6 space-y-6">
      {/* Header */}
      <div className="flex items-start justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white flex items-center gap-3">
            <Shield className="w-6 h-6 text-brand-400" />
            Data Quality
          </h1>
          <p className="text-surface-400 mt-1">
            Monitor and validate data quality across all pipelines using Great Expectations
          </p>
        </div>
        <button
          onClick={() => runAllMutation.mutate()}
          disabled={runAllMutation.isPending}
          className="btn-primary flex items-center gap-2 px-4 py-2 bg-brand-600 hover:bg-brand-500 disabled:opacity-50 rounded-lg text-sm font-medium transition-colors"
        >
          <RefreshCw className={`w-4 h-4 ${runAllMutation.isPending ? "animate-spin" : ""}`} />
          Validate All
        </button>
      </div>

      {/* Summary Cards */}
      {summaryLoading ? (
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          {[...Array(4)].map((_, i) => (
            <StatCardSkeleton key={i} />
          ))}
        </div>
      ) : summary ? (
        <div className="grid grid-cols-1 md:grid-cols-4 gap-4">
          <div className="bg-surface-800/50 border border-surface-700/50 rounded-xl p-4">
            <div className="flex items-center gap-3">
              <div className="p-2 rounded-lg bg-brand-500/10">
                <Activity className="w-5 h-5 text-brand-400" />
              </div>
              <div>
                <p className="text-xs text-surface-400 font-medium">Total Runs</p>
                <p className="text-2xl font-bold text-white">{summary.total_runs}</p>
              </div>
            </div>
          </div>
          <div className="bg-surface-800/50 border border-surface-700/50 rounded-xl p-4">
            <div className="flex items-center gap-3">
              <div className="p-2 rounded-lg bg-emerald-500/10">
                <ShieldCheck className="w-5 h-5 text-emerald-400" />
              </div>
              <div>
                <p className="text-xs text-surface-400 font-medium">Passed</p>
                <p className="text-2xl font-bold text-emerald-400">{summary.passed_runs}</p>
              </div>
            </div>
          </div>
          <div className="bg-surface-800/50 border border-surface-700/50 rounded-xl p-4">
            <div className="flex items-center gap-3">
              <div className="p-2 rounded-lg bg-red-500/10">
                <ShieldX className="w-5 h-5 text-red-400" />
              </div>
              <div>
                <p className="text-xs text-surface-400 font-medium">Failed</p>
                <p className="text-2xl font-bold text-red-400">{summary.failed_runs}</p>
              </div>
            </div>
          </div>
          <div className="bg-surface-800/50 border border-surface-700/50 rounded-xl p-4">
            <div className="flex items-center gap-3">
              <div className="p-2 rounded-lg bg-amber-500/10">
                <Percent className="w-5 h-5 text-amber-400" />
              </div>
              <div>
                <p className="text-xs text-surface-400 font-medium">Success Rate</p>
                <p className="text-2xl font-bold text-amber-400">{summary.overall_success_rate}%</p>
              </div>
            </div>
          </div>
        </div>
      ) : null}

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Suite Stats */}
        <div className="lg:col-span-1 space-y-4">
          <div className="bg-surface-800/50 border border-surface-700/50 rounded-xl p-4">
            <h2 className="text-sm font-semibold text-white mb-4 flex items-center gap-2">
              <BarChart3 className="w-4 h-4 text-brand-400" />
              Suite Performance
            </h2>
            {summaryLoading ? (
              <TableSkeleton rows={6} />
            ) : (
              <div className="space-y-2">
                {summary?.suite_stats.map((stat) => (
                  <button
                    key={stat.suite_name}
                    onClick={() => setActiveSuite(activeSuite === stat.suite_name ? "all" : stat.suite_name)}
                    className={`w-full flex items-center justify-between p-3 rounded-lg text-sm transition-colors ${
                      activeSuite === stat.suite_name
                        ? "bg-brand-600/20 border border-brand-600/30"
                        : "bg-surface-900/50 border border-surface-700/30 hover:bg-surface-700/50"
                    }`}
                  >
                    <div className="flex items-center gap-2">
                      <div
                        className={`w-2 h-2 rounded-full ${
                          stat.avg_success_rate >= 95
                            ? "bg-emerald-400"
                            : stat.avg_success_rate >= 80
                              ? "bg-amber-400"
                              : "bg-red-400"
                        }`}
                      />
                      <span className="capitalize text-surface-200">{stat.suite_name}</span>
                    </div>
                    <div className="flex items-center gap-3">
                      <span className="text-xs text-surface-400">{stat.total_runs} runs</span>
                      <span
                        className={`text-xs font-mono ${
                          stat.avg_success_rate >= 95
                            ? "text-emerald-400"
                            : stat.avg_success_rate >= 80
                              ? "text-amber-400"
                              : "text-red-400"
                        }`}
                      >
                        {stat.avg_success_rate}%
                      </span>
                    </div>
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Quick Validate */}
          <div className="bg-surface-800/50 border border-surface-700/50 rounded-xl p-4">
            <h2 className="text-sm font-semibold text-white mb-4 flex items-center gap-2">
              <List className="w-4 h-4 text-brand-400" />
              Quick Validate
            </h2>
            <div className="space-y-1.5">
              {suites?.map((suite) => (
                <button
                  key={suite}
                  onClick={() => runSuiteMutation.mutate(suite)}
                  disabled={runSuiteMutation.isPending}
                  className="w-full flex items-center justify-between px-3 py-2 rounded-lg text-sm text-surface-300 hover:bg-surface-700/50 border border-surface-700/30 transition-colors disabled:opacity-50"
                >
                  <span className="capitalize">{suite}</span>
                  <RefreshCw className={`w-3.5 h-3.5 ${runSuiteMutation.isPending ? "animate-spin" : ""}`} />
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Runs List + Detail */}
        <div className="lg:col-span-2 space-y-4">
          {/* Recent Runs */}
          <div className="bg-surface-800/50 border border-surface-700/50 rounded-xl p-4">
            <h2 className="text-sm font-semibold text-white mb-4 flex items-center gap-2">
              <Clock className="w-4 h-4 text-brand-400" />
              Recent Validation Runs
              {activeSuite !== "all" && (
                <span className="text-xs font-normal text-brand-400 capitalize ml-2">
                  filtered: {activeSuite}
                </span>
              )}
            </h2>
            {runsLoading ? (
              <TableSkeleton rows={5} />
            ) : runs?.length === 0 ? (
              <div className="text-center py-12">
                <FileText className="w-12 h-12 text-surface-600 mx-auto mb-3" />
                <p className="text-surface-400 text-sm">No validation runs yet</p>
                <p className="text-surface-500 text-xs mt-1">Run a pipeline or trigger validation to see results</p>
              </div>
            ) : (
              <div className="space-y-2">
                {runs?.map((run) => (
                  <button
                    key={run.id}
                    onClick={() => setSelectedRunId(selectedRunId === run.id ? null : run.id)}
                    className={`w-full flex items-center justify-between p-3 rounded-lg text-sm transition-colors ${
                      selectedRunId === run.id
                        ? "bg-brand-600/20 border border-brand-600/30"
                        : "bg-surface-900/50 border border-surface-700/30 hover:bg-surface-700/50"
                    }`}
                  >
                    <div className="flex items-center gap-3">
                      <div className={`flex items-center gap-1.5 px-2 py-1 rounded-md text-xs border ${statusColor(run.status)}`}>
                        {statusIcon(run.status)}
                        <span className="capitalize">{run.status}</span>
                      </div>
                      <span className="capitalize font-medium text-surface-200">{run.suite_name}</span>
                      {run.pipeline_name && (
                        <span className="text-xs text-surface-500 font-mono">via {run.pipeline_name}</span>
                      )}
                    </div>
                    <div className="flex items-center gap-4 text-xs text-surface-400">
                      <span>{run.successful}/{run.total_expectations} passed</span>
                      <span className="font-mono">{run.success_percent}%</span>
                      <span>{new Date(run.created_at).toLocaleTimeString()}</span>
                    </div>
                  </button>
                ))}
              </div>
            )}
          </div>

          {/* Run Detail */}
          {selectedRunId && (
            <div className="bg-surface-800/50 border border-surface-700/50 rounded-xl p-4">
              <h2 className="text-sm font-semibold text-white mb-4 flex items-center gap-2">
                <FileText className="w-4 h-4 text-brand-400" />
                Expectation Details
              </h2>
              {detailLoading ? (
                <ChartSkeleton />
              ) : runDetail ? (
                <div className="space-y-3">
                  <div className="flex items-center gap-3 mb-4">
                    <div className={`flex items-center gap-1.5 px-3 py-1.5 rounded-md text-sm border ${statusColor(runDetail.status)}`}>
                      {statusIcon(runDetail.status)}
                      <span className="capitalize font-medium">{runDetail.status}</span>
                    </div>
                    <span className="text-sm text-surface-300 capitalize">{runDetail.suite_name}</span>
                    <span className="text-xs text-surface-400">
                      {runDetail.successful}/{runDetail.total_expectations} expectations passed
                    </span>
                  </div>
                  <div className="space-y-1 max-h-96 overflow-y-auto">
                    {runDetail.expectations.map((exp) => (
                      <div
                        key={exp.id}
                        className={`flex items-start gap-3 p-3 rounded-lg text-sm ${
                          exp.success
                            ? "bg-emerald-500/5 border border-emerald-500/20"
                            : "bg-red-500/5 border border-red-500/20"
                        }`}
                      >
                        <div className="mt-0.5">
                          {exp.success ? (
                            <CheckCircle2 className="w-4 h-4 text-emerald-400" />
                          ) : (
                            <XCircle className="w-4 h-4 text-red-400" />
                          )}
                        </div>
                        <div className="flex-1 min-w-0">
                          <p className="text-surface-200 font-medium">
                            {formatExpectationType(exp.expectation_type)}
                          </p>
                          {exp.column && (
                            <p className="text-xs text-surface-400 font-mono mt-0.5">on column: {exp.column}</p>
                          )}
                          {!exp.success && exp.unexpected_count != null && (
                            <p className="text-xs text-red-400 mt-1">
                              {exp.unexpected_count} unexpected values
                              {exp.unexpected_percent != null && ` (${exp.unexpected_percent.toFixed(1)}%)`}
                            </p>
                          )}
                          {!exp.success && exp.partial_unexpected_list && exp.partial_unexpected_list.length > 0 && (
                            <div className="mt-1 flex flex-wrap gap-1">
                              {exp.partial_unexpected_list.slice(0, 5).map((v, i) => (
                                <span key={i} className="text-[10px] px-1.5 py-0.5 bg-red-500/10 text-red-300 rounded font-mono">
                                  {String(v).substring(0, 30)}
                                </span>
                              ))}
                            </div>
                          )}
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              ) : null}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
