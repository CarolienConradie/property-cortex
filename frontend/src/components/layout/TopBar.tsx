import { useState, useEffect } from "react";
import { Search, Bell, RefreshCw, Clock } from "lucide-react";
import CountrySwitcher from "@/components/layout/CountrySwitcher";

export default function TopBar() {
  const [time, setTime] = useState(new Date());

  useEffect(() => {
    const interval = setInterval(() => setTime(new Date()), 60_000);
    return () => clearInterval(interval);
  }, []);

  return (
    <header className="h-14 bg-surface-900/80 backdrop-blur-xl border-b border-surface-700/50 flex items-center justify-between px-6">
      <div className="flex items-center flex-1 max-w-xl">
        <div className="relative w-full">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-surface-400" />
          <input
            type="text"
            placeholder="Search properties, suburbs, or addresses..."
            className="w-full pl-10 pr-4 py-2 bg-surface-800 border border-surface-700 rounded-lg text-sm text-surface-100 placeholder-surface-400 focus:outline-none focus:ring-2 focus:ring-brand-500/30 focus:border-brand-500/50 transition-all"
          />
        </div>
      </div>
      <div className="flex items-center gap-3">
        <CountrySwitcher />
        <div className="h-6 w-px bg-surface-700" />
        <div className="flex items-center gap-2 text-xs text-surface-500">
          <Clock className="w-3.5 h-3.5" />
          <span className="font-mono">
            {time.toLocaleTimeString("en-ZA", { hour: "2-digit", minute: "2-digit" })}
          </span>
        </div>
        <div className="h-6 w-px bg-surface-700" />
        <button className="p-2 rounded-lg hover:bg-surface-800 text-surface-400 hover:text-surface-100 transition-all">
          <RefreshCw className="w-4 h-4" />
        </button>
        <button className="p-2 rounded-lg hover:bg-surface-800 text-surface-400 hover:text-surface-100 transition-all relative">
          <Bell className="w-4 h-4" />
          <span className="absolute top-1.5 right-1.5 w-2 h-2 bg-brand-500 rounded-full" />
        </button>
        <div className="h-6 w-px bg-surface-700" />
        <span className="text-xs text-surface-400 font-mono">LIVE</span>
      </div>
    </header>
  );
}
