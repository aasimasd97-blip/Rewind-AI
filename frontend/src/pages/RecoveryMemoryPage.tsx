import React, { useEffect, useState } from "react";
import { Search, Trash2 } from "lucide-react";
import { StatusBadge } from "../components/StatusBadge";
import { api } from "../services/api";
import type { RecoveryMemoryItem } from "../types/api";

export const RecoveryMemoryPage: React.FC = () => {
  const [items, setItems] = useState<RecoveryMemoryItem[]>([]);
  const [query, setQuery] = useState("");
  const [loading, setLoading] = useState(true);

  const load = async (q?: string) => {
    setLoading(true);
    try {
      const res = await api.searchMemory(q);
      setItems(res.items);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    load();
  }, []);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    load(query || undefined);
  };

  const handleDelete = async (id: string) => {
    await api.deleteMemory(id);
    await load(query || undefined);
  };

  return (
    <div className="max-w-7xl mx-auto space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">Recovery Memory</h1>
          <p className="text-sm text-zinc-500 dark:text-zinc-400">
            Persistent SQLite FTS5 knowledge store of verified and failed recovery strategies.
          </p>
        </div>

        <form onSubmit={handleSearch} className="flex items-center gap-2">
          <div className="relative">
            <Search className="w-3.5 h-3.5 absolute left-2.5 top-2.5 text-zinc-400" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search error type or keyword..."
              className="pl-8 pr-3 py-1.5 text-xs rounded border border-zinc-300 dark:border-zinc-700 bg-transparent w-64"
            />
          </div>
          <button
            type="submit"
            className="px-3 py-1.5 text-xs rounded bg-indigo-600 text-white hover:bg-indigo-500"
          >
            Search
          </button>
        </form>
      </div>

      {loading ? (
        <div className="text-sm text-zinc-500">Searching recovery memory...</div>
      ) : items.length === 0 ? (
        <div className="p-8 text-center text-sm text-zinc-500 border border-zinc-200 dark:border-zinc-800 rounded-lg">
          No recovery memory entries match your search yet.
        </div>
      ) : (
        <div className="space-y-3">
          {items.map((m) => (
            <div
              key={m.id}
              className="p-4 rounded-lg border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 text-xs space-y-2"
            >
              <div className="flex items-center justify-between gap-3">
                <div className="flex items-center gap-2">
                  <span className="font-mono font-semibold text-indigo-500">
                    {m.error_type}
                  </span>
                  <StatusBadge value={m.outcome} />
                  <span className="text-zinc-500">
                    {m.framework} • sig:{m.error_signature}
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() => handleDelete(m.id)}
                  className="p-1 text-zinc-400 hover:text-rose-500"
                  title="Delete memory entry"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                </button>
              </div>
              <div>
                <span className="font-semibold">Root Cause:</span> {m.root_cause_summary}
              </div>
              <div className="text-zinc-500">
                <span className="font-semibold text-zinc-400">Strategy:</span>{" "}
                {String(m.recovery_strategy.title || "")} —{" "}
                {String(m.recovery_strategy.description || "")}
              </div>
              <div className="text-[11px] text-zinc-500">
                Duration: {m.duration_ms}ms • Recorded:{" "}
                {new Date(m.created_at).toLocaleString()}
              </div>
            </div>
          ))}
        </div>
      )}
    </div>
  );
};
