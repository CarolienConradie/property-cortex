import { NavLink, useNavigate } from "react-router-dom";
import {
  Home,
  Map,
  Search,
  TrendingUp,
  Calculator,
  BarChart3,
  GitCompare,
  Brain,
  Shield,
  ShieldCheck,
  BookOpen,
  Settings,
  PieChart,
  Building2,
  MessageSquare,
  LogIn,
  LogOut,
  Key,
  Tag,
  FlaskConical,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useAuthStore } from "@/stores/useAuthStore";
import { auth } from "@/lib/api";

const publicNav = [
  { name: "Dashboard", href: "/", icon: Home },
  { name: "Interactive Map", href: "/map", icon: Map },
  { name: "Property Search", href: "/properties", icon: Search },
  { name: "Suburb Explorer", href: "/suburbs", icon: Building2 },
  { name: "Market Trends", href: "/market", icon: TrendingUp },
  { name: "Investment Calculator", href: "/invest", icon: Calculator },
  { name: "Compare Suburbs", href: "/compare", icon: GitCompare },
  { name: "For Sale Listings", href: "/listings", icon: Tag },
  { name: "Model Evaluation", href: "/model-evaluation", icon: FlaskConical },
  { name: "Documentation", href: "/docs", icon: BookOpen },
];

const protectedNav = [
  { name: "Predictions", href: "/predictions", icon: BarChart3 },
  { name: "Portfolio", href: "/portfolio", icon: PieChart },
  { name: "Data Quality", href: "/data-quality", icon: ShieldCheck },
  { name: "Machine Learning", href: "/ml", icon: Brain },
  { name: "AI Assistant", href: "/assistant", icon: MessageSquare },
  { name: "Admin", href: "/admin", icon: Settings },
];

export default function Sidebar() {
  const navigate = useNavigate();
  const { user, isAuthenticated, logout } = useAuthStore();

  const handleLogout = async () => {
    try {
      await auth.logout();
    } catch {
      // ignore errors on logout
    }
    logout();
    navigate("/login");
  };

  return (
    <aside className="w-64 bg-surface-900 border-r border-surface-700/50 flex flex-col">
      <div className="p-5 border-b border-surface-700/50">
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-gradient-to-br from-brand-500 to-brand-700 flex items-center justify-center">
            <Shield className="w-4 h-4 text-white" />
          </div>
          <div>
            <h1 className="text-sm font-semibold text-white">Property Cortex</h1>
            <p className="text-[10px] text-surface-400 font-mono">v0.1.0 · Intelligence</p>
          </div>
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
