import React, { useEffect, useState } from "react";
import { NavLink, Outlet } from "react-router-dom";
import {
  Activity,
  Brain,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Container,
  FlaskConical,
  FolderGit2,
  History,
  LayoutDashboard,
  Moon,
  PlayCircle,
  Settings,
  ShieldCheck,
  Sparkles,
  Sun,
} from "lucide-react";
import { api } from "../services/api";
import type { SystemHealthResponse } from "../types/api";

const NAV_ITEMS = [
  { to: "/", label: "Dashboard", icon: LayoutDashboard },
  { to: "/workspace", label: "Project Workspace", icon: FolderGit2 },
  { to: "/investigations/new", label: "New Investigation", icon: PlayCircle },
  { to: "/investigations/live", label: "Live Investigation", icon: Activity },
  { to: "/laboratory", label: "Recovery Laboratory", icon: FlaskConical },
  { to: "/approval", label: "Recovery Approval", icon: ShieldCheck },
  { to: "/history", label: "Recovery History", icon: History },
  { to: "/memory", label: "Recovery Memory", icon: Brain },
  { to: "/settings", label: "Settings", icon: Settings },
];

export const AppLayout: React.FC = () => {
  const [collapsed, setCollapsed] = useState(false);
  const [dark, setDark] = useState(true);
  const [health, setHealth] = useState<SystemHealthResponse | null>(null);

  useEffect(() => {
    const root = document.documentElement;
    if (dark) root.classList.add("dark");
    else root.classList.remove("dark");
  }, [dark]);

  useEffect(() => {
    api.getHealth().then(setHealth).catch(() => setHealth(null));
    const timer = setInterval(() => {
      api.getHealth().then(setHealth).catch(() => {});
    }, 30000);
    return () => clearInterval(timer);
  }, []);

  return (
    <div className="min-h-screen flex bg-slate-50 dark:bg-zinc-950 text-slate-900 dark:text-zinc-100">
      {/* Sidebar */}
      <aside
        className={`${
          collapsed ? "w-16" : "w-60"
        } shrink-0 border-r border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 flex flex-col transition-all duration-150`}
      >
        <div className="h-14 px-3 flex items-center justify-between border-b border-zinc-200 dark:border-zinc-800">
          {!collapsed && (
            <div className="flex items-center gap-2 min-w-0">
              <div className="h-7 w-7 rounded bg-indigo-600 text-white flex items-center justify-center font-bold text-xs shrink-0">
                R
              </div>
              <div className="truncate">
                <div className="text-sm font-semibold tracking-tight">Rewind AI</div>
                <div className="text-[11px] text-zinc-500 dark:text-zinc-400">
                  Verified Recovery
                </div>
              </div>
            </div>
          )}
          <button
            type="button"
            onClick={() => setCollapsed((c) => !c)}
            aria-label="Toggle sidebar"
            className="p-1.5 rounded hover:bg-zinc-100 dark:hover:bg-zinc-800 text-zinc-500"
          >
            {collapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
          </button>
        </div>

        <nav className="flex-1 p-2 space-y-1 overflow-y-auto">
          {NAV_ITEMS.map(({ to, label, icon: Icon }) => (
            <NavLink
              key={to}
              to={to}
              end={to === "/"}
              className={({ isActive }) =>
                `flex items-center gap-2.5 px-2.5 py-2 rounded-md text-sm transition-colors ${
                  isActive
                    ? "bg-indigo-600/10 text-indigo-600 dark:text-indigo-400 font-medium"
                    : "text-zinc-600 dark:text-zinc-400 hover:bg-zinc-100 dark:hover:bg-zinc-800/70 hover:text-zinc-900 dark:hover:text-zinc-100"
                }`
              }
              title={label}
            >
              <Icon className="w-4 h-4 shrink-0" />
              {!collapsed && <span className="truncate">{label}</span>}
            </NavLink>
          ))}
        </nav>

        <div className="p-2 border-t border-zinc-200 dark:border-zinc-800">
          <button
            type="button"
            onClick={() => setDark((d) => !d)}
            className="w-full flex items-center justify-center gap-2 px-2.5 py-1.5 rounded-md text-xs border border-zinc-200 dark:border-zinc-700 hover:bg-zinc-100 dark:hover:bg-zinc-800"
          >
            {dark ? <Sun className="w-3.5 h-3.5" /> : <Moon className="w-3.5 h-3.5" />}
            {!collapsed && <span>{dark ? "Light Mode" : "Dark Mode"}</span>}
          </button>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 px-5 border-b border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 flex items-center justify-between gap-4">
          <div className="text-xs text-zinc-500 dark:text-zinc-400 flex items-center gap-3">
            <span className="font-medium text-zinc-700 dark:text-zinc-200">
              Evidence-Driven Multi-Candidate Recovery Platform
            </span>
            {health && (
              <span className="hidden md:inline text-zinc-400">
                v{health.version} • Python {health.python_version}
              </span>
            )}
          </div>

          <div className="flex items-center gap-3 text-xs">
            <div
              className={`flex items-center gap-1.5 px-2.5 py-1 rounded border ${
                health?.docker.available && health?.docker.image_present
                  ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
                  : "border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-300"
              }`}
              title={health?.docker.message || "Checking Docker status"}
            >
              <Container className="w-3.5 h-3.5" />
              <span>
                {health?.docker.available && health?.docker.image_present
                  ? "Docker Sandbox Ready"
                  : "Read-Only Mode (No Docker)"}
              </span>
            </div>

            <div
              className={`flex items-center gap-1.5 px-2.5 py-1 rounded border ${
                health?.groq.configured
                  ? "border-indigo-500/30 bg-indigo-500/10 text-indigo-700 dark:text-indigo-300"
                  : "border-zinc-300 dark:border-zinc-700 bg-zinc-100 dark:bg-zinc-800 text-zinc-600 dark:text-zinc-400"
              }`}
              title={health?.groq.status_message || "Checking Groq status"}
            >
              <Sparkles className="w-3.5 h-3.5" />
              <span>
                {health?.groq.configured
                  ? `Groq: ${health.groq.selected_model}`
                  : "Deterministic Mode"}
              </span>
            </div>

            {health?.status === "ok" && (
              <span className="hidden sm:inline-flex items-center gap-1 text-emerald-600 dark:text-emerald-400">
                <CheckCircle2 className="w-3.5 h-3.5" /> API Online
              </span>
            )}
          </div>
        </header>

        <main className="flex-1 p-6 overflow-y-auto">
          <Outlet />
        </main>
      </div>
    </div>
  );
};
