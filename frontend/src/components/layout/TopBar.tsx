import { useState, useEffect, type Ref } from "react";
import { Clock, Menu } from "lucide-react";
import CountrySwitcher from "@/components/layout/CountrySwitcher";
import { useAppStore } from "@/stores/useAppStore";

interface TopBarProps {
  /** The layout returns focus here when the navigation drawer closes. */
  menuButtonRef?: Ref<HTMLButtonElement>;
}

// There used to be a search box, a refresh button and an alerts bell here. None
// of the three was wired to anything: the search had no handler, the refresh
// button refreshed nothing, and the bell's unread dot was permanent. Controls
// that look live and do nothing are the UI version of an endpoint that returns
// an empty list, so they were removed rather than left as decoration.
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
      <div className="flex items-center flex-1 min-w-0">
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
      </div>
      <div className="flex items-center gap-3 shrink-0">
        <CountrySwitcher />
        {/* Below `sm` the clock and LIVE badge are dropped: on the narrowest
            phones they do not fit beside the menu button and country switcher,
            and neither is something anyone acts on. */}
        <div className="hidden sm:flex items-center gap-3">
          <div className="h-6 w-px bg-surface-700" />
          <div className="flex items-center gap-2 text-xs text-surface-500">
            <Clock className="w-3.5 h-3.5" />
            <span className="font-mono">
              {time.toLocaleTimeString("en-ZA", { hour: "2-digit", minute: "2-digit" })}
            </span>
          </div>
          <div className="h-6 w-px bg-surface-700" />
          <span className="text-xs text-surface-400 font-mono">LIVE</span>
        </div>
      </div>
    </header>
  );
}
