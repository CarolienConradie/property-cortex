import { useState } from "react";
import { motion } from "framer-motion";
import { GitCompare, Plus, X } from "lucide-react";
import { formatCurrency } from "@/lib/utils";

interface SuburbData {
  name: string;
  medianPrice: number;
  avgYield: number;
  appreciation: number;
  crimeIndex: number;
  walkScore: number;
  schoolDensity: number;
}

const mockData: Record<string, SuburbData> = {
  Claremont: { name: "Claremont", medianPrice: 2850000, avgYield: 5.2, appreciation: 7.1, crimeIndex: 3.2, walkScore: 85, schoolDensity: 12 },
  Durbanville: { name: "Durbanville", medianPrice: 3200000, avgYield: 4.8, appreciation: 8.3, crimeIndex: 2.1, walkScore: 62, schoolDensity: 8 },
  "Sea Point": { name: "Sea Point", medianPrice: 4200000, avgYield: 4.5, appreciation: 5.6, crimeIndex: 3.8, walkScore: 92, schoolDensity: 5 },
  Rondebosch: { name: "Rondebosch", medianPrice: 3500000, avgYield: 4.9, appreciation: 6.8, crimeIndex: 2.8, walkScore: 78, schoolDensity: 15 },
  Stellenbosch: { name: "Stellenbosch", medianPrice: 3800000, avgYield: 5.5, appreciation: 9.2, crimeIndex: 1.9, walkScore: 70, schoolDensity: 10 },
};

export default function CompareSuburbs() {
  const [selectedSuburbs, setSelectedSuburbs] = useState<string[]>(["Claremont", "Durbanville"]);

  const addSuburb = (name: string) => {
    if (selectedSuburbs.length < 4 && !selectedSuburbs.includes(name)) {
      setSelectedSuburbs([...selectedSuburbs, name]);
    }
  };

  const removeSuburb = (name: string) => {
    setSelectedSuburbs(selectedSuburbs.filter((s) => s !== name));
  };

  const availableSuburbs = Object.keys(mockData).filter((s) => !selectedSuburbs.includes(s));

  const metrics = [
    { label: "Median Price", key: "medianPrice" as const, format: (v: number) => formatCurrency(v) },
    { label: "Avg Rental Yield", key: "avgYield" as const, format: (v: number) => `${v.toFixed(1)}%` },
    { label: "Appreciation (YoY)", key: "appreciation" as const, format: (v: number) => `${v.toFixed(1)}%` },
    { label: "Crime Index", key: "crimeIndex" as const, format: (v: number) => v.toFixed(1) },
    { label: "Walk Score", key: "walkScore" as const, format: (v: number) => `${v}/100` },
    { label: "School Density", key: "schoolDensity" as const, format: (v: number) => `${v}/km²` },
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
          {selectedSuburbs.map((name) => (
            <span key={name} className="flex items-center gap-2 px-3 py-1.5 bg-brand-600/20 text-brand-300 rounded-lg text-sm border border-brand-600/30">
              {name}
              <button onClick={() => removeSuburb(name)} className="hover:text-white transition-colors">
                <X className="w-3 h-3" />
              </button>
            </span>
          ))}
          {selectedSuburbs.length < 4 && (
            <div className="relative group">
              <button className="flex items-center gap-1 px-3 py-1.5 bg-surface-800 text-surface-300 rounded-lg text-sm border border-surface-600 hover:border-surface-500 transition-all">
                <Plus className="w-3 h-3" /> Add Suburb
              </button>
              <div className="absolute top-full left-0 mt-1 w-40 bg-surface-800 border border-surface-700 rounded-lg shadow-2xl opacity-0 invisible group-hover:opacity-100 group-hover:visible transition-all z-10">
                {availableSuburbs.map((s) => (
                  <button key={s} onClick={() => addSuburb(s)} className="block w-full text-left px-3 py-2 text-sm text-surface-300 hover:bg-surface-700 hover:text-white first:rounded-t-lg last:rounded-b-lg">
                    {s}
                  </button>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>

      <div className="glass-panel overflow-hidden">
        <table className="w-full">
          <thead>
            <tr className="border-b border-surface-700/50">
              <th className="text-left p-4 text-sm font-medium text-surface-400">Metric</th>
              {selectedSuburbs.map((name) => (
                <th key={name} className="p-4 text-sm font-medium text-brand-300">{name}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {metrics.map((metric) => (
              <tr key={metric.key} className="border-b border-surface-700/50 last:border-0">
                <td className="p-4 text-sm text-surface-300">{metric.label}</td>
                {selectedSuburbs.map((name) => {
                  const data = mockData[name];
                  if (!data) return <td key={name} className="p-4 text-sm text-surface-500">-</td>;
                  const values = selectedSuburbs.map((s) => mockData[s]?.[metric.key] ?? 0);
                  const max = Math.max(...values);
                  const isBest = data[metric.key] === max;
                  return (
                    <td key={name} className={`p-4 text-sm font-mono ${isBest && metric.key !== "crimeIndex" ? "text-emerald-300" : "text-white"}`}>
                      {metric.format(data[metric.key])}
                    </td>
                  );
                })}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}
