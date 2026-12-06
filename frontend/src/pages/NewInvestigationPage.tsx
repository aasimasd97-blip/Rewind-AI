import React, { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { PlayCircle } from "lucide-react";
import { api } from "../services/api";
import type { ProjectResponse } from "../types/api";

export const NewInvestigationPage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();

  const [projects, setProjects] = useState<ProjectResponse[]>([]);
  const [projectId, setProjectId] = useState(searchParams.get("project") || "");
  const [failingCommand, setFailingCommand] = useState("");
  const [traceback, setTraceback] = useState("");
  const [logExcerpt, setLogExcerpt] = useState("");
  const [description, setDescription] = useState("");

  const [timeoutSeconds, setTimeoutSeconds] = useState(60);
  const [maxCandidates, setMaxCandidates] = useState(3);
  const [maxParallel, setMaxParallel] = useState(2);
  const [allowNetwork, setAllowNetwork] = useState(false);
  const [approvedCommand, setApprovedCommand] = useState(false);
  const [runGitBisect, setRunGitBisect] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.listProjects().then((list) => {
      setProjects(list);
      const chosen =
        list.find((p) => p.id === (searchParams.get("project") || "")) || list[0];
      if (chosen) {
        setProjectId(chosen.id);
        if (chosen.intelligence.suggested_commands.length > 0) {
          setFailingCommand(chosen.intelligence.suggested_commands[0]);
        }
      }
    });
  }, []);

  const selectedProject = projects.find((p) => p.id === projectId);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!projectId) return;
    setSubmitting(true);
    setError(null);
    try {
      const inv = await api.createInvestigation({
        project_id: projectId,
        failing_command: failingCommand || undefined,
        error_traceback: traceback || undefined,
        log_excerpt: logExcerpt || undefined,
        problem_description: description || undefined,
        constraints: {
          timeout_seconds: timeoutSeconds,
          max_candidates: maxCandidates,
          max_parallel_candidates: maxParallel,
          allow_network_install: allowNetwork,
          approved_command: approvedCommand,
          run_git_bisect: runGitBisect,
        },
      });
      navigate(`/investigations/live?id=${inv.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to start investigation");
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div className="max-w-4xl mx-auto space-y-6">
      <div>
        <h1 className="text-xl font-semibold">New Failure Investigation</h1>
        <p className="text-sm text-zinc-500 dark:text-zinc-400">
          Configure reproduction command, optional traceback/logs, and sandbox execution constraints.
        </p>
      </div>

      <form
        onSubmit={handleSubmit}
        className="p-6 rounded-lg border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 space-y-4"
      >
        <div>
          <label className="block text-xs font-medium text-zinc-500 mb-1">
            Target Project
          </label>
          <select
            required
            value={projectId}
            onChange={(e) => {
              setProjectId(e.target.value);
              const proj = projects.find((p) => p.id === e.target.value);
              if (proj && proj.intelligence.suggested_commands[0]) {
                setFailingCommand(proj.intelligence.suggested_commands[0]);
              }
            }}
            className="w-full px-3 py-2 text-sm rounded border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-950"
          >
            <option value="">Select a project...</option>
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} ({p.framework})
              </option>
            ))}
          </select>
        </div>

        <div>
          <label className="block text-xs font-medium text-zinc-500 mb-1">
            Failing / Startup Command
          </label>
          <input
            type="text"
            value={failingCommand}
            onChange={(e) => setFailingCommand(e.target.value)}
            placeholder="e.g. python main.py or python -m pytest"
            className="w-full px-3 py-2 text-sm rounded border border-zinc-300 dark:border-zinc-700 bg-transparent font-mono"
          />
          {selectedProject && selectedProject.intelligence.suggested_commands.length > 0 && (
            <div className="flex flex-wrap gap-1.5 mt-2">
              {selectedProject.intelligence.suggested_commands.map((cmd) => (
                <button
                  key={cmd}
                  type="button"
                  onClick={() => setFailingCommand(cmd)}
                  className="text-[11px] font-mono px-2 py-0.5 rounded border border-zinc-300 dark:border-zinc-700 hover:bg-zinc-100 dark:hover:bg-zinc-800"
                >
                  {cmd}
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs font-medium text-zinc-500 mb-1">
              Error Traceback (optional)
            </label>
            <textarea
              rows={5}
              value={traceback}
              onChange={(e) => setTraceback(e.target.value)}
              placeholder="Paste Python traceback..."
              className="w-full px-3 py-2 text-xs rounded border border-zinc-300 dark:border-zinc-700 bg-transparent font-mono"
            />
          </div>
          <div>
            <label className="block text-xs font-medium text-zinc-500 mb-1">
              Log Excerpt (optional)
            </label>
            <textarea
              rows={5}
              value={logExcerpt}
              onChange={(e) => setLogExcerpt(e.target.value)}
              placeholder="Paste startup or test logs..."
              className="w-full px-3 py-2 text-xs rounded border border-zinc-300 dark:border-zinc-700 bg-transparent font-mono"
            />
          </div>
        </div>

        <div>
          <label className="block text-xs font-medium text-zinc-500 mb-1">
            Problem Description (optional)
          </label>
          <input
            type="text"
            value={description}
            onChange={(e) => setDescription(e.target.value)}
            placeholder="Briefly describe what failed or changed recently"
            className="w-full px-3 py-2 text-sm rounded border border-zinc-300 dark:border-zinc-700 bg-transparent"
          />
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-4 pt-2 border-t border-zinc-200 dark:border-zinc-800">
          <div>
            <label className="block text-xs text-zinc-500 mb-1">Timeout (seconds)</label>
            <input
              type="number"
              min={5}
              max={300}
              value={timeoutSeconds}
              onChange={(e) => setTimeoutSeconds(Number(e.target.value))}
              className="w-full px-3 py-1.5 text-sm rounded border border-zinc-300 dark:border-zinc-700 bg-transparent"
            />
          </div>
          <div>
            <label className="block text-xs text-zinc-500 mb-1">Max Candidates</label>
            <input
              type="number"
              min={1}
              max={5}
              value={maxCandidates}
              onChange={(e) => setMaxCandidates(Number(e.target.value))}
              className="w-full px-3 py-1.5 text-sm rounded border border-zinc-300 dark:border-zinc-700 bg-transparent"
            />
          </div>
          <div>
            <label className="block text-xs text-zinc-500 mb-1">
              Parallel Candidate Limit
            </label>
            <input
              type="number"
              min={1}
              max={4}
              value={maxParallel}
              onChange={(e) => setMaxParallel(Number(e.target.value))}
              className="w-full px-3 py-1.5 text-sm rounded border border-zinc-300 dark:border-zinc-700 bg-transparent"
            />
          </div>
        </div>

        <div className="flex flex-wrap gap-5 text-xs">
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={approvedCommand}
              onChange={(e) => setApprovedCommand(e.target.checked)}
            />
            <span>Authorize custom command outside default prefixes</span>
          </label>
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={allowNetwork}
              onChange={(e) => setAllowNetwork(e.target.checked)}
            />
            <span>Authorize sandbox network for pip dependency installs</span>
          </label>
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={runGitBisect}
              onChange={(e) => setRunGitBisect(e.target.checked)}
            />
            <span>Run isolated Git regression bisect</span>
          </label>
        </div>

        {error && (
          <div className="p-2.5 rounded bg-rose-500/10 text-rose-500 text-xs">{error}</div>
        )}

        <button
          type="submit"
          disabled={submitting || !projectId}
          className="inline-flex items-center gap-2 px-4 py-2 rounded-md bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white text-sm font-medium"
        >
          <PlayCircle className="w-4 h-4" />
          {submitting ? "Starting Investigation..." : "Start Investigation"}
        </button>
      </form>
    </div>
  );
};
