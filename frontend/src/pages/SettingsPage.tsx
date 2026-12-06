import React, { useEffect, useState } from "react";
import { Save } from "lucide-react";
import { api } from "../services/api";
import type { SettingsResponse, SystemHealthResponse } from "../types/api";

export const SettingsPage: React.FC = () => {
  const [health, setHealth] = useState<SystemHealthResponse | null>(null);
  const [settings, setSettings] = useState<SettingsResponse | null>(null);
  const [savedMsg, setSavedMsg] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api.getHealth(), api.getSettings()]).then(([h, s]) => {
      setHealth(h);
      setSettings(s);
    });
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!settings) return;
    const updated = await api.updateSettings(settings);
    setSettings(updated);
    setSavedMsg("Settings saved.");
    setTimeout(() => setSavedMsg(null), 3000);
  };

  if (!settings || !health) {
    return <div className="text-sm text-zinc-500">Loading settings...</div>;
  }

  return (
    <div className="max-w-4xl mx-auto space-y-6">
      <div>
        <h1 className="text-xl font-semibold">System &amp; Sandbox Settings</h1>
        <p className="text-sm text-zinc-500 dark:text-zinc-400">
          Configure Groq model routing, Docker sandbox limits, privacy, and retention policies.
        </p>
      </div>

      {/* Docker & Groq Status Cards */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
        <div className="p-4 rounded-lg border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 space-y-2">
          <div className="font-semibold text-sm">Docker Sandbox Status</div>
          <div>{health.docker.message}</div>
          {health.docker.setup_guide.length > 0 && (
            <ul className="list-disc pl-4 space-y-1 text-zinc-500">
              {health.docker.setup_guide.map((step, i) => (
                <li key={i}>{step}</li>
              ))}
            </ul>
          )}
        </div>

        <div className="p-4 rounded-lg border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 space-y-2">
          <div className="font-semibold text-sm">Groq AI Configuration</div>
          <div>{health.groq.status_message}</div>
          <div className="text-zinc-500">
            API Key Present: {health.groq.api_key_present ? "Yes" : "No (Deterministic Mode)"}
          </div>
          <div className="text-zinc-500">
            Discovered Models: {health.groq.available_models.length}
          </div>
        </div>
      </div>

      <form
        onSubmit={handleSave}
        className="p-5 rounded-lg border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 space-y-4 text-sm"
      >
        <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
          <div>
            <label className="block text-xs text-zinc-500 mb-1">
              Primary Groq Model
            </label>
            <select
              value={settings.groq_default_model}
              onChange={(e) =>
                setSettings({ ...settings, groq_default_model: e.target.value })
              }
              className="w-full px-3 py-2 text-xs rounded border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-950 font-mono"
            >
              <option value="">Auto-select discovered model</option>
              {health.groq.available_models.map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          </div>
          <div>
            <label className="block text-xs text-zinc-500 mb-1">
              Fallback Groq Model
            </label>
            <select
              value={settings.groq_fallback_model}
              onChange={(e) =>
                setSettings({ ...settings, groq_fallback_model: e.target.value })
              }
              className="w-full px-3 py-2 text-xs rounded border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-950 font-mono"
            >
              <option value="">Auto-select fallback</option>
              {health.groq.available_models.map((m) => (
                <option key={m} value={m}>
                  {m}
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
          <div>
            <label className="block text-xs text-zinc-500 mb-1">Timeout (s)</label>
            <input
              type="number"
              value={settings.sandbox_timeout_seconds}
              onChange={(e) =>
                setSettings({
                  ...settings,
                  sandbox_timeout_seconds: Number(e.target.value),
                })
              }
              className="w-full px-3 py-1.5 text-xs rounded border border-zinc-300 dark:border-zinc-700 bg-transparent"
            />
          </div>
          <div>
            <label className="block text-xs text-zinc-500 mb-1">Memory Limit</label>
            <input
              type="text"
              value={settings.sandbox_memory_limit}
              onChange={(e) =>
                setSettings({ ...settings, sandbox_memory_limit: e.target.value })
              }
              className="w-full px-3 py-1.5 text-xs rounded border border-zinc-300 dark:border-zinc-700 bg-transparent font-mono"
            />
          </div>
          <div>
            <label className="block text-xs text-zinc-500 mb-1">Parallel Limit</label>
            <input
              type="number"
              min={1}
              max={4}
              value={settings.max_parallel_candidates}
              onChange={(e) =>
                setSettings({
                  ...settings,
                  max_parallel_candidates: Number(e.target.value),
                })
              }
              className="w-full px-3 py-1.5 text-xs rounded border border-zinc-300 dark:border-zinc-700 bg-transparent"
            />
          </div>
          <div>
            <label className="block text-xs text-zinc-500 mb-1">Retention (days)</label>
            <input
              type="number"
              min={1}
              max={365}
              value={settings.retention_days}
              onChange={(e) =>
                setSettings({ ...settings, retention_days: Number(e.target.value) })
              }
              className="w-full px-3 py-1.5 text-xs rounded border border-zinc-300 dark:border-zinc-700 bg-transparent"
            />
          </div>
        </div>

        <div className="flex flex-wrap gap-6 text-xs">
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={settings.redact_secrets}
              onChange={(e) =>
                setSettings({ ...settings, redact_secrets: e.target.checked })
              }
            />
            <span>Redact credentials &amp; tokens from logs and LLM prompts</span>
          </label>
          <label className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={settings.allow_sandbox_network}
              onChange={(e) =>
                setSettings({ ...settings, allow_sandbox_network: e.target.checked })
              }
            />
            <span>Allow sandbox network access by default (not recommended)</span>
          </label>
        </div>

        {savedMsg && <div className="text-xs text-emerald-500">{savedMsg}</div>}

        <button
          type="submit"
          className="inline-flex items-center gap-2 px-4 py-2 rounded-md bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-medium"
        >
          <Save className="w-4 h-4" /> Save Settings
        </button>
      </form>
    </div>
  );
};
