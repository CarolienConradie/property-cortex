import { useState } from "react";
import { motion } from "framer-motion";
import { Layers, Filter } from "lucide-react";

export default function InteractiveMap() {
  const [activeLayer, setActiveLayer] = useState("properties");

  const layers = [
    { id: "properties", label: "Properties" },
    { id: "heatmap", label: "Price Heatmap" },
    { id: "amenities", label: "Amenities" },
    { id: "crime", label: "Crime Stats" },
    { id: "transport", label: "Transport" },
    { id: "flood", label: "Flood Zones" },
  ];

  return (
    <div className="h-full flex animate-fade-in">
      <div className="flex-1 relative bg-surface-900 rounded-xl overflow-hidden border border-surface-700/50">
        <div className="absolute inset-0 flex items-center justify-center">
          <div className="text-center">
            <div className="w-16 h-16 mx-auto mb-4 rounded-xl bg-gradient-to-br from-brand-500/20 to-brand-600/10 border border-brand-500/20 flex items-center justify-center">
              <Layers className="w-8 h-8 text-brand-400" />
            </div>
            <h3 className="text-lg font-semibold text-white mb-2">Interactive Map</h3>
            <p className="text-surface-400 text-sm max-w-md">
              Map view requires Mapbox GL or Deck.gl to be configured.
              Set VITE_MAPBOX_TOKEN in your environment.
            </p>
            <div className="mt-4 flex items-center justify-center gap-2 text-xs text-surface-500">
              <div className="flex items-center gap-1">
                <div className="w-3 h-3 rounded bg-brand-500/30" />
                <span>Properties</span>
              </div>
              <div className="flex items-center gap-1">
                <div className="w-3 h-3 rounded bg-emerald-500/30" />
                <span>Parks</span>
              </div>
              <div className="flex items-center gap-1">
                <div className="w-3 h-3 rounded bg-amber-500/30" />
                <span>Schools</span>
              </div>
            </div>
          </div>
        </div>
      </div>

      <div className="w-72 ml-4 space-y-4">
        <div className="glass-panel p-4">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-semibold text-white flex items-center gap-2">
              <Layers className="w-3 h-3 text-brand-400" />
              Map Layers
            </h3>
          </div>
          <div className="space-y-1">
            {layers.map((layer) => (
              <button
                key={layer.id}
                onClick={() => setActiveLayer(layer.id)}
                className={`w-full text-left px-3 py-2 rounded-lg text-sm transition-all ${
                  activeLayer === layer.id
                    ? "bg-brand-600/20 text-brand-300 border border-brand-600/30"
                    : "text-surface-300 hover:bg-surface-800"
                }`}
              >
                {layer.label}
              </button>
            ))}
          </div>
        </div>

        <div className="glass-panel p-4">
          <div className="flex items-center justify-between mb-3">
            <h3 className="text-sm font-semibold text-white flex items-center gap-2">
              <Filter className="w-3 h-3 text-brand-400" />
              Filters
            </h3>
          </div>
          <div className="space-y-3">
            <select className="input-field text-sm">
              <option>All Property Types</option>
              <option>Houses</option>
              <option>Apartments</option>
              <option>Townhouses</option>
            </select>
            <div className="flex gap-2">
              <input type="number" placeholder="Min" className="input-field text-sm w-1/2" />
              <input type="number" placeholder="Max" className="input-field text-sm w-1/2" />
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
