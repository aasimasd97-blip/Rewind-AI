import React, { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import {
  Activity,
  AlertTriangle,
  CheckCircle2,
  FolderPlus,
  GitBranch,
  Play,
  RotateCcw,
  Upload,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { StatusBadge } from "../components/StatusBadge";
import { api } from "../services/api";
import type {
  InvestigationResponse,
  OperationalStatsResponse,
  ProjectResponse,
} from "../types/api";

export const DashboardPage: React.FC = () => {
  const navigate = useNavigate();
  const [projects, setProjects] = useState<ProjectResponse[]>([]);
  const [investigations, setInvestigations] = useState<InvestigationResponse[]>([]);
  const [stats, setStats] = useState<OperationalStatsResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Import state
  const [importMode, setImportMode] = useState<"local" | "zip" | "git">("local");
  const [localPath, setLocalPath] = useState("");
  const [projName, setProjName] = useState("");
  const [zipFile, setZipFile] = useState<File | null>(null);
  const [gitUrl, setGitUrl] = useState("");
  const [gitBranch, setGitBranch] = useState("");
  const [gitAuthorized, setGitAuthorized] = useState(false);
  const [importing, setImporting] = useState(false);
  const [importError, setImportError] = useState<string | null>(null);

  const loadAll = async () => {
    setLoading(true);
    setError(null);
    try {
      const [p, inv, st] = await Promise.all([
        api.listProjects(),
        api.listInvestigations(),
        api.getStats(),
      ]);
      setProjects(p);
      setInvestigations(inv);
      setStats(st);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to load dashboard");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleImport = async (e: React.FormEvent) => {
    e.preventDefault();
    setImporting(true);
    setImportError(null);
    try {
      let created: ProjectResponse;
      if (importMode === "local") {
        created = await api.importLocal(localPath, projName || undefined);
      } else if (importMode === "zip") {
        if (!zipFile) throw new Error("Select a .zip file first.");
        created = await api.importZip(zipFile, projName || undefined);
      } else {
        created = await api.importGit(
          gitUrl,
          gitAuthorized,
          gitBranch || undefined,
          projName || undefined
        );
      }
      setLocalPath("");
      setProjName("");
      setZipFile(null);
      setGitUrl("");
      await loadAll();
      navigate(`/workspace?project=${created.id}`);
    } catch (err) {
      setImportError(err instanceof Error ? err.message : "Import failed");
    } finally {
      setImporting(false);
    }
  };

  const chartData = stats
    ? [
        { name: "Projects", count: stats.total_projects },
        { name: "Investigations", count: stats.total_investigations },
        { name: "Verified", count: stats.verified_recoveries },
        { name: "Failed", count: stats.failed_recoveries },
        { name: "Rolled Back", count: stats.rolled_back_recoveries },
        { name: "Memory", count: stats.memory_entries_count },
      ]
    : [];

  return (
    <div className="space-y-6 max-w-7xl mx-auto">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold tracking-tight">Operations Dashboard</h1>
          <p className="text-sm text-zinc-500 dark:text-zinc-400">
            Real-time overview of imported projects, active investigations, and verified recoveries.
          </p>
        </div>
        <button
          type="button"
          onClick={() => navigate("/investigations/new")}
          className="inline-flex items-center gap-2 px-3.5 py-2 rounded-md bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-medium"
        >
          <Play className="w-4 h-4" /> New Investigation
        </button>
      </div>

      {error && (
        <div className="p-3 rounded-md border border-rose-500/40 bg-rose-500/10 text-rose-600 dark:text-rose-300 text-sm">
          {error}
        </div>
      )}

      {/* KPI Row */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
        <div className="p-4 rounded-lg border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900">
          <div className="text-xs text-zinc-500 flex items-center justify-between">
            <span>Imported Projects</span>
            <FolderPlus className="w-4 h-4 text-indigo-500" />
          </div>
          <div className="mt-2 text-2xl font-semibold">{stats?.total_projects ?? 0}</div>
        </div>
        <div className="p-4 rounded-lg border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900">
          <div className="text-xs text-zinc-500 flex items-center justify-between">
            <span>Investigation Sessions</span>
            <Activity className="w-4 h-4 text-sky-500" />
          </div>
          <div className="mt-2 text-2xl font-semibold">
            {stats?.total_investigations ?? 0}
          </div>
        </div>
        <div className="p-4 rounded-lg border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900">
          <div className="text-xs text-zinc-500 flex items-center justify-between">
            <span>Verified Recoveries</span>
            <CheckCircle2 className="w-4 h-4 text-emerald-500" />
          </div>
          <div className="mt-2 text-2xl font-semibold text-emerald-600 dark:text-emerald-400">
            {stats?.verified_recoveries ?? 0}
          </div>
        </div>
        <div className="p-4 rounded-lg border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900">
          <div className="text-xs text-zinc-500 flex items-center justify-between">
            <span>Failed / Rolled Back</span>
            <AlertTriangle className="w-4 h-4 text-rose-500" />
          </div>
          <div className="mt-2 text-2xl font-semibold">
            {(stats?.failed_recoveries ?? 0) + (stats?.rolled_back_recoveries ?? 0)}
          </div>
        </div>
      </div>

      {/* Import Project + Operational Chart */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="p-5 rounded-lg border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold">Import Software Project</h2>
            <div className="flex gap-1 text-xs bg-zinc-100 dark:bg-zinc-800 p-1 rounded">
              {(["local", "zip", "git"] as const).map((mode) => (
                <button
                  key={mode}
                  type="button"
                  onClick={() => setImportMode(mode)}
                  className={`px-2.5 py-1 rounded capitalize ${
                    importMode === mode
                      ? "bg-white dark:bg-zinc-700 font-medium shadow-sm"
                      : "text-zinc-500"
                  }`}
                >
                  {mode}
                </button>
              ))}
            </div>
          </div>

          <form onSubmit={handleImport} className="space-y-3">
            {importMode === "local" && (
              <div>
                <label className="block text-xs text-zinc-500 mb-1">
                  Local Directory Path
                </label>
                <input
                  type="text"
                  required
                  value={localPath}
                  onChange={(e) => setLocalPath(e.target.value)}
                  placeholder="C:\path\to\python\project"
                  className="w-full px-3 py-2 text-sm rounded border border-zinc-300 dark:border-zinc-700 bg-transparent font-mono"
                />
              </div>
            )}

            {importMode === "zip" && (
              <div>
                <label className="block text-xs text-zinc-500 mb-1">
                  Project ZIP Archive
                </label>
                <label className="flex items-center gap-2 px-3 py-2 rounded border border-dashed border-zinc-300 dark:border-zinc-700 cursor-pointer text-sm">
                  <Upload className="w-4 h-4 text-zinc-400" />
                  <span>{zipFile ? zipFile.name : "Choose .zip file..."}</span>
                  <input
                    type="file"
                    accept=".zip"
                    className="hidden"
                    onChange={(e) => setZipFile(e.target.files?.[0] || null)}
                  />
                </label>
              </div>
            )}

            {importMode === "git" && (
              <div className="space-y-2">
                <div>
                  <label className="block text-xs text-zinc-500 mb-1">
                    HTTPS Git Repository URL
                  </label>
                  <input
                    type="url"
                    required
                    value={gitUrl}
                    onChange={(e) => setGitUrl(e.target.value)}
                    placeholder="https://github.com/org/repo.git"
                    className="w-full px-3 py-2 text-sm rounded border border-zinc-300 dark:border-zinc-700 bg-transparent font-mono"
                  />
                </div>
                <input
                  type="text"
                  value={gitBranch}
                  onChange={(e) => setGitBranch(e.target.value)}
                  placeholder="Branch (optional)"
                  className="w-full px-3 py-2 text-sm rounded border border-zinc-300 dark:border-zinc-700 bg-transparent font-mono"
                />
                <label className="flex items-center gap-2 text-xs text-zinc-600 dark:text-zinc-300">
                  <input
                    type="checkbox"
                    checked={gitAuthorized}
                    onChange={(e) => setGitAuthorized(e.target.checked)}
                  />
                  <span>I authorize cloning this external repository.</span>
                </label>
              </div>
            )}

            <div>
              <label className="block text-xs text-zinc-500 mb-1">
                Display Name (optional)
              </label>
              <input
                type="text"
                value={projName}
                onChange={(e) => setProjName(e.target.value)}
                placeholder="Auto-detected if blank"
                className="w-full px-3 py-2 text-sm rounded border border-zinc-300 dark:border-zinc-700 bg-transparent"
              />
            </div>

            {importError && (
              <div className="text-xs text-rose-500 bg-rose-500/10 p-2 rounded">
                {importError}
              </div>
            )}

            <button
              type="submit"
              disabled={importing}
              className="px-4 py-2 rounded-md bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white text-sm font-medium inline-flex items-center gap-2"
            >
              <GitBranch className="w-4 h-4" />
              {importing ? "Importing & Scanning..." : "Import Project"}
            </button>
          </form>
        </div>

        <div className="p-5 rounded-lg border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 flex flex-col">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold">Operational Statistics</h2>
            <span className="text-xs text-zinc-500">
              Avg Duration: {Math.round(stats?.avg_investigation_duration_ms ?? 0)} ms • LLM Tokens:{" "}
              {stats?.total_llm_tokens ?? 0}
            </span>
          </div>
          <div className="flex-1 min-h-[220px]">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={chartData}>
                <CartesianGrid strokeDasharray="3 3" stroke="#27272a" opacity={0.3} />
                <XAxis dataKey="name" tick={{ fontSize: 11 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 11 }} />
                <Tooltip />
                <Bar dataKey="count" fill="#6366f1" radius={[4, 4, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          </div>
        </div>
      </div>

      {/* Projects & Recent Activity */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="p-5 rounded-lg border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900">
          <h2 className="text-sm font-semibold mb-3">Imported Projects</h2>
          {loading ? (
            <div className="text-sm text-zinc-500">Loading projects...</div>
          ) : projects.length === 0 ? (
            <div className="text-sm text-zinc-500 py-6 text-center">
              No projects imported yet. Import a local directory, ZIP, or Git repo above.
            </div>
          ) : (
            <div className="divide-y divide-zinc-200 dark:divide-zinc-800">
              {projects.map((p) => (
                <div
                  key={p.id}
                  className="py-2.5 flex items-center justify-between gap-3 text-sm"
                >
                  <div className="min-w-0">
                    <button
                      type="button"
                      onClick={() => navigate(`/workspace?project=${p.id}`)}
                      className="font-medium hover:text-indigo-500 truncate block text-left"
                    >
                      {p.name}
                    </button>
                    <div className="text-xs text-zinc-500 truncate">
                      {p.framework} • {p.intelligence.python_file_count} py files •{" "}
                      {p.source_type}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => navigate(`/investigations/new?project=${p.id}`)}
                    className="px-2.5 py-1 text-xs rounded border border-zinc-300 dark:border-zinc-700 hover:bg-zinc-100 dark:hover:bg-zinc-800 shrink-0"
                  >
                    Investigate
                  </button>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="p-5 rounded-lg border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900">
          <div className="flex items-center justify-between mb-3">
            <h2 className="text-sm font-semibold">Recent Activity</h2>
            <button
              type="button"
              onClick={loadAll}
              className="text-xs text-zinc-500 hover:text-zinc-300 inline-flex items-center gap-1"
            >
              <RotateCcw className="w-3 h-3" /> Refresh
            </button>
          </div>
          {investigations.length === 0 ? (
            <div className="text-sm text-zinc-500 py-6 text-center">
              No investigation sessions recorded yet.
            </div>
          ) : (
            <div className="divide-y divide-zinc-200 dark:divide-zinc-800">
              {investigations.slice(0, 8).map((inv) => (
                <div
                  key={inv.id}
                  className="py-2.5 flex items-center justify-between gap-3 text-sm"
                >
                  <div className="min-w-0">
                    <button
                      type="button"
                      onClick={() => navigate(`/investigations/live?id=${inv.id}`)}
                      className="font-medium hover:text-indigo-500 truncate block text-left"
                    >
                      {inv.project_name || inv.project_id.slice(0, 8)} —{" "}
                      <span className="font-mono text-xs">
                        {inv.failing_command || "Static/Log"}
                      </span>
                    </button>
                    <div className="text-xs text-zinc-500">
                      {inv.evidence.length} evidence • {inv.hypotheses.length} hypotheses
                    </div>
                  </div>
                  <StatusBadge value={inv.status} />
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
};
