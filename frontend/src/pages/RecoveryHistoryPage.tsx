import React, { useEffect, useState } from "react";
import { RotateCcw, Search } from "lucide-react";
import { StatusBadge } from "../components/StatusBadge";
import { api } from "../services/api";
import type { InvestigationResponse, TransactionResponse } from "../types/api";

export const RecoveryHistoryPage: React.FC = () => {
  const [transactions, setTransactions] = useState<TransactionResponse[]>([]);
  const [investigations, setInvestigations] = useState<InvestigationResponse[]>([]);
  const [query, setQuery] = useState("");
  const [statusFilter, setStatusFilter] = useState("ALL");
  const [message, setMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = async () => {
    const [txs, invs] = await Promise.all([
      api.listTransactions(),
      api.listInvestigations(),
    ]);
    setTransactions(txs);
    setInvestigations(invs);
  };

  useEffect(() => {
    load();
  }, []);

  const handleRollback = async (txId: string) => {
    setMessage(null);
    setError(null);
    try {
      const res = await api.rollbackTransaction(txId, "Manual rollback from Recovery History");
      setMessage(res.message);
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Rollback failed");
    }
  };

  const filteredTx = transactions.filter((t) => {
    if (statusFilter !== "ALL" && t.status !== statusFilter) return false;
    if (query) {
      const q = query.toLowerCase();
      return (
        t.id.toLowerCase().includes(q) ||
        t.investigation_id.toLowerCase().includes(q) ||
        t.backup_dir.toLowerCase().includes(q)
      );
    }
    return true;
  });

  return (
    <div className="max-w-7xl mx-auto space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">Recovery History &amp; Rollback</h1>
          <p className="text-sm text-zinc-500 dark:text-zinc-400">
            Audit applied recovery transactions, inspect SHA-256 backups, and safely roll back changes.
          </p>
        </div>

        <div className="flex items-center gap-2">
          <div className="relative">
            <Search className="w-3.5 h-3.5 absolute left-2.5 top-2.5 text-zinc-400" />
            <input
              type="text"
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Filter transactions..."
              className="pl-8 pr-3 py-1.5 text-xs rounded border border-zinc-300 dark:border-zinc-700 bg-transparent"
            />
          </div>
          <select
            value={statusFilter}
            onChange={(e) => setStatusFilter(e.target.value)}
            className="px-2.5 py-1.5 text-xs rounded border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-900"
          >
            <option value="ALL">All Statuses</option>
            <option value="APPLIED">APPLIED</option>
            <option value="ROLLED_BACK">ROLLED_BACK</option>
            <option value="ROLLBACK_CONFLICT">ROLLBACK_CONFLICT</option>
          </select>
        </div>
      </div>

      {message && (
        <div className="p-3 rounded bg-emerald-500/10 border border-emerald-500/30 text-emerald-700 dark:text-emerald-300 text-xs">
          {message}
        </div>
      )}
      {error && (
        <div className="p-3 rounded bg-rose-500/10 border border-rose-500/30 text-rose-600 dark:text-rose-300 text-xs">
          {error}
        </div>
      )}

      <div className="rounded-lg border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 overflow-hidden">
        <div className="px-4 py-3 border-b border-zinc-200 dark:border-zinc-800 text-sm font-semibold">
          Recovery Transactions ({filteredTx.length})
        </div>
        {filteredTx.length === 0 ? (
          <div className="p-6 text-center text-xs text-zinc-500">
            No recovery transactions recorded yet.
          </div>
        ) : (
          <div className="divide-y divide-zinc-200 dark:divide-zinc-800">
            {filteredTx.map((tx) => (
              <div key={tx.id} className="p-4 flex flex-wrap items-center justify-between gap-4 text-xs">
                <div className="space-y-1">
                  <div className="flex items-center gap-2">
                    <span className="font-mono font-semibold">{tx.id.slice(0, 12)}</span>
                    <StatusBadge value={tx.status} />
                    <span className="text-zinc-500">
                      {new Date(tx.created_at).toLocaleString()}
                    </span>
                  </div>
                  <div className="text-zinc-500">
                    Files modified: {Object.keys(tx.modified_file_hashes).join(", ") || "none"}
                  </div>
                  <div className="font-mono text-[11px] text-zinc-500">
                    Backup: {tx.backup_dir}
                  </div>
                </div>

                <div>
                  {tx.status === "APPLIED" && (
                    <button
                      type="button"
                      onClick={() => handleRollback(tx.id)}
                      className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded border border-violet-500/40 text-violet-600 dark:text-violet-300 hover:bg-violet-500/10"
                    >
                      <RotateCcw className="w-3.5 h-3.5" /> Rollback Transaction
                    </button>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      <div className="rounded-lg border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 overflow-hidden">
        <div className="px-4 py-3 border-b border-zinc-200 dark:border-zinc-800 text-sm font-semibold">
          All Investigation Sessions ({investigations.length})
        </div>
        <div className="divide-y divide-zinc-200 dark:divide-zinc-800">
          {investigations.map((inv) => (
            <div key={inv.id} className="px-4 py-3 flex items-center justify-between text-xs">
              <div>
                <div className="font-medium">
                  {inv.project_name || inv.project_id.slice(0, 8)} —{" "}
                  <span className="font-mono">{inv.failing_command || "Log/Static"}</span>
                </div>
                <div className="text-zinc-500">
                  Duration: {inv.metrics.investigation_duration_ms}ms • Verified candidates:{" "}
                  {inv.metrics.verified_candidates_count}
                </div>
              </div>
              <StatusBadge value={inv.status} />
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
