import { useEffect, useRef } from "react";
import { Outlet, useLocation } from "react-router-dom";
import Sidebar from "./Sidebar";
import TopBar from "./TopBar";
import ErrorBoundary from "@/components/ui/ErrorBoundary";
import DataAttribution from "./DataAttribution";
import { useAppStore } from "@/stores/useAppStore";
import { DEMO } from "@/demo/flag";
import DemoBanner from "@/demo/DemoBanner";

export default function Layout() {
  const sidebarOpen = useAppStore((s) => s.sidebarOpen);
  const setSidebarOpen = useAppStore((s) => s.setSidebarOpen);
  const { pathname } = useLocation();
  const menuButton = useRef<HTMLButtonElement>(null);
  const wasOpen = useRef(false);

  // Following a link is the end of using the drawer, so it closes on navigation.
  useEffect(() => {
    setSidebarOpen(false);
  }, [pathname, setSidebarOpen]);

  useEffect(() => {
    if (sidebarOpen) {
      wasOpen.current = true;
      const onKey = (e: KeyboardEvent) => {
        if (e.key === "Escape") setSidebarOpen(false);
      };
      window.addEventListener("keydown", onKey);
      return () => window.removeEventListener("keydown", onKey);
    }
    // Closing hands focus back to the menu button rather than dropping it on
    // <body> behind a drawer that is no longer there. It is the menu button
    // specifically, not "whatever was focused before opening": React runs the
    // Sidebar's effect first, and that moves focus to its close button — which
    // is hidden by the time this would restore it, so focus was lost. The
    // wasOpen guard keeps this from stealing focus on first render.
    if (wasOpen.current) {
      wasOpen.current = false;
      menuButton.current?.focus();
    }
  }, [sidebarOpen, setSidebarOpen]);

  return (
    <div className="flex h-screen overflow-hidden">
      {/* Every page put the sidebar ahead of its content in the tab order, so
          reaching the page meant tabbing past the whole navigation each time.
          Visible only when focused, which is the point: it is for keyboard and
          screen-reader users and invisible to everyone else. */}
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:fixed focus:left-4 focus:top-4 focus:z-50 focus:rounded-lg focus:bg-brand-600 focus:px-4 focus:py-2 focus:text-sm focus:font-medium focus:text-white focus:outline-none focus:ring-2 focus:ring-brand-300"
      >
        Skip to main content
      </a>
      {sidebarOpen && (
        <div
          className="fixed inset-0 z-30 bg-surface-950/70 backdrop-blur-sm md:hidden"
          onClick={() => setSidebarOpen(false)}
          aria-hidden="true"
        />
      )}
      <Sidebar open={sidebarOpen} onClose={() => setSidebarOpen(false)} />
      <div className="flex flex-col flex-1 min-w-0 overflow-hidden">
        {/* Above the top bar and outside <main>, so it is the first thing in
            the reading order on every page and scrolls away with none of them. */}
        {DEMO && <DemoBanner />}
        <TopBar menuButtonRef={menuButton} />
        <main id="main" tabIndex={-1} className="flex-1 overflow-y-auto p-4 md:p-6">
          <ErrorBoundary>
            <Outlet />
          </ErrorBoundary>
          <DataAttribution />
        </main>
      </div>
    </div>
  );
}
