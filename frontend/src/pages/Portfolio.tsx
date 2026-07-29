import { motion } from "framer-motion";
import { PieChart, TrendingUp, Plus } from "lucide-react";

export default function Portfolio() {
  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center justify-between">
        <div>
          <h1 className="text-2xl font-bold text-white">Portfolio</h1>
          <p className="text-surface-400 text-sm mt-1">Track and manage your property portfolio</p>
        </div>
        <button className="btn-primary flex items-center gap-2">
          <Plus className="w-4 h-4" />
          Add Property
        </button>
      </div>
      <div className="glass-panel p-12 flex flex-col items-center justify-center">
        <div className="w-16 h-16 rounded-xl bg-gradient-to-br from-brand-500/20 to-brand-600/10 border border-brand-500/20 flex items-center justify-center mb-4">
          <PieChart className="w-8 h-8 text-brand-400" />
        </div>
        <h3 className="text-lg font-semibold text-white mb-2">No Properties Yet</h3>
        <p className="text-surface-400 text-sm mb-4">Start building your portfolio by adding properties you're tracking.</p>
        <button className="btn-primary flex items-center gap-2">
          <Plus className="w-4 h-4" />
          Add Your First Property
        </button>
      </div>
    </div>
  );
}
