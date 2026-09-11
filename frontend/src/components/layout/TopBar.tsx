import { useState, useEffect, type Ref } from "react";
import { Search, Bell, RefreshCw, Clock, Menu } from "lucide-react";
import CountrySwitcher from "@/components/layout/CountrySwitcher";
import { useAppStore } from "@/stores/useAppStore";

interface TopBarProps {
  /** The layout returns focus here when the navigation drawer closes. */
  menuButtonRef?: Ref<HTMLButtonElement>;
}

export default function TopBar({ menuButtonRef }: TopBarProps) {
  const [time, setTime] = useState(new Date());
  const sidebarOpen = useAppStore((s) => s.sidebarOpen);
  const setSidebarOpen = useAppStore((s) => s.setSidebarOpen);

  useEffect(() => {
    const interval = setInterval(() => setTime(new Date()), 60_000);
    return () => clearInterval(interval);
  }, []);

  return (
    <header className="h-14 bg-surface-900/80 backdrop-blur-xl border-b border-surface-700/50 flex items-center justify-between gap-3 px-4 md:px-6">
      <div className="flex items-center gap-2 flex-1 min-w-0 max-w-xl">
        <button
          ref={menuButtonRef}
          type="button"
          onClick={() => setSidebarOpen(true)}
          aria-label="Open navigation"
          aria-expanded={sidebarOpen}
          aria-controls="app-sidebar"
          className="md:hidden shrink-0 p-2 -ml-2 rounded-lg text-surface-300 hover:text-surface-100 hover:bg-surface-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500/60 transition-colors"
        >
          <Menu className="w-5 h-5" />
        </button>
        <div className="relative w-full min-w-0">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-4 h-4 text-surface-400" />
          <input
            type="text"
            placeholder="Search properties, suburbs, or addresses..."
            className="w-full pl-10 pr-4 py-2 bg-surface-800 border border-surface-700 rounded-lg text-sm text-surface-100 placeholder-surface-400 focus:outline-none focus:ring-2 focus:ring-brand-500/30 focus:border-brand-500/50 transition-all"
          />
        </div>
      </div>
      <div className="flex items-center gap-3 shrink-0">
        <CountrySwitcher />
        {/* Below `sm` the clock, refresh, alerts and LIVE badge are dropped. At
            375px they held their full width and crushed everything to their
            left — the country switcher ended up drawn on top of the menu button,
            which made the navigation impossible to open. */}
        <div className="hidden sm:flex items-center gap-3">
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
      </div>
    </header>
  );
}
