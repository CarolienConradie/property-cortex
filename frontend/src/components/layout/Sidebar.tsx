import { useEffect, useRef } from "react";
import { NavLink, useNavigate } from "react-router-dom";
import {
  Home,
  Map,
  Search,
  Brain,
  Shield,
  BookOpen,
  Settings,
  LogIn,
  LogOut,
  Key,
  FlaskConical,
  Compass,
  X,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useAuthStore } from "@/stores/useAuthStore";
import { DEMO } from "@/demo/flag";

const publicNav = [
  { name: "Dashboard", href: "/", icon: Home },
  // Only in the full application: the demo registers no /recommend route, and a
  // link to a route that does not exist is a dead end rather than a feature.
  ...(DEMO ? [] : [{ name: "Find a property", href: "/recommend", icon: Compass }]),
  { name: "Interactive Map", href: "/map", icon: Map },
  { name: "Property Search", href: "/properties", icon: Search },
  { name: "Model Evaluation", href: "/model-evaluation", icon: FlaskConical },
  // Same reason as /recommend: the demo registers no /docs route, because
  // almost every link on that page goes into the private repository.
  ...(DEMO ? [] : [{ name: "Documentation", href: "/docs", icon: BookOpen }]),
];

const protectedNav = [
  { name: "Machine Learning", href: "/ml", icon: Brain },
  { name: "Admin", href: "/admin", icon: Settings },
];

interface SidebarProps {
  /** Drawer state below `md`. From `md` up the sidebar is always shown. */
  open: boolean;
  onClose: () => void;
}

export default function Sidebar({ open, onClose }: SidebarProps) {
  const navigate = useNavigate();
  const { user, isAuthenticated, logout } = useAuthStore();
  const closeButton = useRef<HTMLButtonElement>(null);

  // Opening the drawer moves focus into it, so a keyboard user is not left
  // tabbing through the page underneath.
  useEffect(() => {
    if (open) closeButton.current?.focus();
  }, [open]);

  const handleLogout = async () => {
    // Imported here rather than at module scope, and behind the flag, so that
    // `lib/api.ts` — the only module that names /auth/login, /auth/register and
    // the API-key endpoints — is eliminated from the demo build entirely. With
    // DEMO a literal, Rollup drops this branch and the import with it, leaving
    // the demo bundle with no code that can call an auth endpoint at all.
    if (!DEMO) {
      try {
        const { auth } = await import("@/lib/api");
        await auth.logout();
      } catch {
        // ignore errors on logout
      }
    }
    logout();
    navigate(DEMO ? "/" : "/login");
  };

  return (
    <aside
      id="app-sidebar"
      aria-label="Main navigation"
      className={cn(
        "w-64 shrink-0 bg-surface-900 border-r border-surface-700/50 flex flex-col",
        // Below md the sidebar is an off-canvas drawer over the page, because a
        // 256px column on a 375px phone leaves 119px for the page itself. From
        // md up it sits in the layout as before, whatever `open` says.
        "fixed inset-y-0 left-0 z-40 md:static md:z-auto md:translate-x-0",
        "duration-200 ease-out motion-reduce:transition-none",
        // `invisible` when closed takes the off-screen links out of the tab
        // order and the accessibility tree. A transition takes its properties
        // from the state it is moving TO, so visibility is transitioned only on
        // the way closed — it stays visible until the slide-out finishes — and
        // not on the way open, where it must flip at once: an element that is
        // still `hidden` cannot take focus, and the close button is focused the
        // moment the drawer opens.
        open
          ? "translate-x-0 shadow-2xl shadow-black/50 transition-transform"
          : "-translate-x-full max-md:invisible transition-[transform,visibility]",
      )}
    >
      <div className="p-5 border-b border-surface-700/50">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-brand-500 to-brand-700 flex items-center justify-center">
            <Shield className="w-4 h-4 text-white" />
          </div>
          <div className="flex-1 min-w-0">
            {/* Not an h1: this is the product name in the chrome, and every
                page already has its own h1. Two of them on a page leaves a
                screen reader with no single answer to "what is this page". */}
            <span className="text-sm font-semibold text-white">Property Cortex</span>
            <p className="text-[10px] text-surface-400 font-mono">v0.1.0 · Intelligence</p>
          </div>
          <button
            ref={closeButton}
            type="button"
            onClick={onClose}
            aria-label="Close navigation"
            className="md:hidden p-2 -mr-2 rounded-lg text-surface-400 hover:text-surface-100 hover:bg-surface-800 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-brand-500/60 transition-colors"
          >
            <X className="w-4 h-4" />
          </button>
        </div>
      </div>
      <nav className="flex-1 overflow-y-auto p-3 space-y-1">
        {publicNav.map((item) => (
          <NavLink
            key={item.name}
            to={item.href}
            className={({ isActive }) =>
              cn(
                "flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-all duration-200",
                isActive
                  ? "bg-brand-600/20 text-brand-300 border border-brand-600/30"
                  : "text-surface-300 hover:bg-surface-800 hover:text-surface-100 border border-transparent",
              )
            }
          >
            <item.icon className="w-4 h-4 flex-shrink-0" />
            {item.name}
          </NavLink>
        ))}

        {isAuthenticated && (
          <>
            <div className="pt-3 pb-1">
              <p className="px-3 text-[10px] font-medium text-surface-500 uppercase tracking-wider">
                Insights
              </p>
            </div>
            {protectedNav.map((item) => (
              <NavLink
                key={item.name}
                to={item.href}
                className={({ isActive }) =>
                  cn(
                    "flex items-center gap-3 px-3 py-2 rounded-lg text-sm font-medium transition-all duration-200",
                    isActive
                      ? "bg-brand-600/20 text-brand-300 border border-brand-600/30"
                      : "text-surface-300 hover:bg-surface-800 hover:text-surface-100 border border-transparent",
                  )
                }
              >
                <item.icon className="w-4 h-4 flex-shrink-0" />
                {item.name}
              </NavLink>
            ))}
          </>
        )}
      </nav>

      {isAuthenticated && user ? (
        <div className="p-4 border-t border-surface-700/50 space-y-2">
          <NavLink
            to="/api-keys"
            className="flex items-center gap-3 px-3 py-2 rounded-lg text-sm text-surface-300 hover:bg-surface-800 hover:text-surface-100 transition-all duration-200"
          >
            <Key className="w-4 h-4" />
            API Keys
          </NavLink>
          <div className="flex items-center gap-3 px-3">
            <div className="w-8 h-8 rounded-full bg-brand-600/20 flex items-center justify-center text-xs font-medium text-brand-400">
              {user.display_name.charAt(0).toUpperCase()}
            </div>
            <div className="flex-1 min-w-0">
              <p className="text-xs font-medium text-surface-200 truncate">{user.display_name}</p>
              <p className="text-[10px] text-surface-400 truncate">{user.email}</p>
            </div>
            <button
              onClick={handleLogout}
              className="p-1.5 text-surface-400 hover:text-surface-200 hover:bg-surface-800 rounded-lg transition-colors"
              title="Sign out"
            >
              <LogOut className="w-4 h-4" />
            </button>
          </div>
        </div>
      ) : DEMO ? (
        /* No sign-in link: the demo has no /login route and the application is
           invite-only, so the honest footer says what the build is rather than
           offering a door that opens onto nothing. */
        <div className="p-4 border-t border-surface-700/50">
          <p className="px-3 text-[10px] leading-relaxed text-surface-500">
            Public demo · read-only
            <br />
            Accounts are invite-only.
          </p>
        </div>
      ) : (
        <div className="p-4 border-t border-surface-700/50">
          <NavLink
            to="/login"
            className="flex items-center gap-3 px-3 py-2 rounded-lg text-sm text-surface-300 hover:bg-surface-800 hover:text-surface-100 transition-all duration-200"
          >
            <LogIn className="w-4 h-4" />
            Sign in
          </NavLink>
        </div>
      )}
    </aside>
  );
}
