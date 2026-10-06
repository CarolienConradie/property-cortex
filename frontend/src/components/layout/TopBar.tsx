import { useState, useEffect, type Ref } from "react";
import { Clock, Menu } from "lucide-react";
import { useAppStore } from "@/stores/useAppStore";
import { useCountryStore } from "@/stores/useCountryStore";

interface TopBarProps {
  /** The layout returns focus here when the navigation drawer closes. */
  menuButtonRef?: Ref<HTMLButtonElement>;
}

// There used to be a search box, a refresh button, an alerts bell and a "LIVE"
// badge here. None was wired to anything: the search had no handler, the
// refresh button refreshed nothing, the bell's unread dot was permanent, and
// LIVE was fixed text asserting a live connection that nothing checked. Things
// that look live and do nothing are the UI version of an endpoint that returns
// an empty list, so they were removed rather than left as decoration.
export default function TopBar({ menuButtonRef }: TopBarProps) {
  const [time, setTime] = useState(new Date());
  const meta = useCountryStore((s) => s.meta());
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
        {/* What the money on every page actually is. This was the second half
            of a country switcher; the switcher went when South Africa did, but
            the label stayed — "sale price" and "municipal valuation" are
            different quantities and the reader should never have to guess. */}
        <span className="text-[11px] text-surface-400" title={meta.valueNote}>
          {meta.valueLabel}
        </span>
        {/* Below `sm` the clock is dropped: on the narrowest phones it does not
            fit beside the menu button, and it is not something anyone acts on. */}
        <div className="hidden sm:flex items-center gap-3">
          <div className="h-6 w-px bg-surface-700" />
          <div className="flex items-center gap-2 text-xs text-surface-500">
            <Clock className="w-3.5 h-3.5" />
            <span className="font-mono">
              {time.toLocaleTimeString(meta.locale, { hour: "2-digit", minute: "2-digit" })}
            </span>
          </div>
        </div>
      </div>
    </header>
  );
}
