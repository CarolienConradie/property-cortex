import { useState } from "react";
import { GitCompare, Plus, X, Loader2 } from "lucide-react";
import { useQuery } from "@tanstack/react-query";
import { apiFetch, formatCurrency } from "@/lib/utils";

interface SuburbData {
  code: string;
  name: string;
  population: number | null;
  avg_income: number | null;
  crime_index: number | null;
  walk_score: number | null;
  transit_score: number | null;
  median_price: number | null;
  total_sales: number;
  appreciation: number | null;
}

export default function CompareSuburbs() {
  const [selectedSuburbs, setSelectedSuburbs] = useState<string[]>([]);

  const { data: suburbsList } = useQuery<{ results: Array<{ code: string; name: string }> }>({
    queryKey: ["suburbs-all"],
    queryFn: () => apiFetch("/suburbs/search?page_size=100"),
  });

  const suburbOptions = suburbsList?.results ?? [];

  const codes = selectedSuburbs.join(",");
  const { data: compareData, isLoading } = useQuery<{ suburbs: SuburbData[] }>({
    queryKey: ["suburbs-compare", codes],
    queryFn: () => apiFetch(`/suburbs/compare?suburb_codes=${codes}`),
    enabled: selectedSuburbs.length > 0,
  });

  const addSuburb = (code: string) => {
    if (selectedSuburbs.length < 4 && !selectedSuburbs.includes(code)) {
      setSelectedSuburbs([...selectedSuburbs, code]);
    }
  };

  const removeSuburb = (code: string) => {
    setSelectedSuburbs(selectedSuburbs.filter((s) => s !== code));
  };

  const allSuburbs = compareData?.suburbs ?? [];
  const availableOptions = suburbOptions.filter(
    (s: { code: string; name: string }) => !selectedSuburbs.includes(s.code)
  );
  const [showDropdown, setShowDropdown] = useState(false);

  const metrics = [
    { label: "Median Price", key: "median_price" as const, format: (v: number | null) => v ? formatCurrency(v) : "-" },
    { label: "Appreciation (YoY)", key: "appreciation" as const, format: (v: number | null) => v != null ? `${v.toFixed(1)}%` : "-" },
    { label: "Total Sales", key: "total_sales" as const, format: (v: number | null) => v != null ? v.toLocaleString() : "-" },
    { label: "Crime Index", key: "crime_index" as const, format: (v: number | null) => v != null ? v.toFixed(1) : "-" },
    { label: "Avg Income", key: "avg_income" as const, format: (v: number | null) => v ? formatCurrency(v) : "-" },
  ];

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">Compare Suburbs</h1>
          <p className="text-surface-400 text-sm mt-1">Compare up to 4 suburbs across key metrics</p>
        </div>
      </div>

      <div className="glass-panel p-4">
        <div className="flex items-center gap-3 flex-wrap">
          {allSuburbs.map((s) => (
            <span key={s.code} className="flex items-center gap-2 px-3 py-1.5 bg-brand-600/20 text-brand-300 rounded-lg text-sm border border-brand-600/30">
              {s.name}
              <button onClick={() => removeSuburb(s.code)} className="hover:text-white transition-colors">
                <X className="w-3 h-3" />
              </button>
            </span>
          ))}
          {selectedSuburbs.length < 4 && (
            <div className="relative">
              <button
                onClick={() => setShowDropdown(!showDropdown)}
                className="flex items-center gap-1 px-3 py-1.5 bg-surface-800 text-surface-300 rounded-lg text-sm border border-surface-600 hover:border-surface-500 transition-all"
              >
                <Plus className="w-3 h-3" /> Add Suburb
              </button>
              {showDropdown && (
                <div className="fixed top-1/2 left-1/2 -translate-x-1/2 -translate-y-1/2 w-72 max-h-64 bg-surface-800 border border-surface-700 rounded-xl shadow-2xl z-50 overflow-y-auto">
                  <div className="sticky top-0 bg-surface-800 px-3 py-2 border-b border-surface-700 text-xs text-surface-400 font-medium">
                    Select a suburb
                  </div>
                  {availableOptions.length > 0 ? (
                    availableOptions.map((s: { code: string; name: string }) => (
                      <button
                        key={s.code}
                        onClick={() => { addSuburb(s.code); setShowDropdown(false); }}
                        className="block w-full text-left px-3 py-2 text-sm text-surface-300 hover:bg-surface-700 hover:text-white"
                      >
                        {s.name}
                      </button>
                    ))
                  ) : (
                    <p className="px-3 py-8 text-sm text-surface-500 text-center">No more suburbs available</p>
                  )}
                </div>
              )}
            </div>
          )}
        </div>
      </div>

      {isLoading ? (
        <div className="flex items-center justify-center py-12">
          <Loader2 className="w-6 h-6 text-brand-400 animate-spin" />
        </div>
      ) : allSuburbs.length > 0 ? (
        <div className="glass-panel overflow-hidden">
          <table className="w-full">
            <thead>
              <tr className="border-b border-surface-700/50">
                <th className="text-left p-4 text-sm font-medium text-surface-400">Metric</th>
                {allSuburbs.map((s) => (
                  <th key={s.code} className="p-4 text-sm font-medium text-brand-300">{s.name}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {metrics.map((metric) => (
                <tr key={metric.key} className="border-b border-surface-700/50 last:border-0">
                  <td className="p-4 text-sm text-surface-300">{metric.label}</td>
                  {allSuburbs.map((s) => {
                    const values = allSuburbs.map((s2) => s2[metric.key] ?? 0);
                    const max = Math.max(...values);
                    const isBest = (s[metric.key] ?? 0) === max;
                    return (
                      <td key={s.code} className={`p-4 text-sm font-mono ${isBest && metric.key !== "crime_index" ? "text-emerald-300" : "text-white"}`}>
                        {metric.format(s[metric.key])}
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <div className="glass-panel p-12 text-center">
          <GitCompare className="w-12 h-12 text-surface-600 mx-auto mb-4" />
          <h3 className="text-lg font-medium text-surface-300 mb-2">Select suburbs to compare</h3>
          <p className="text-sm text-surface-500">Add up to 4 suburbs above to see a side-by-side comparison.</p>
        </div>
      )}
    </div>
  );
}
