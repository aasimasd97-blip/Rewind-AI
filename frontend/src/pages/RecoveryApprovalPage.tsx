import React, { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { AlertTriangle, CheckCircle2, ShieldCheck, XCircle } from "lucide-react";
import { DiffViewer } from "../components/DiffViewer";
import { StatusBadge } from "../components/StatusBadge";
import { api } from "../services/api";
import type {
  InvestigationResponse,
  RecoveryCandidateResponse,
  TransactionResponse,
} from "../types/api";

export const RecoveryApprovalPage: React.FC = () => {
  const [searchParams] = useSearchParams();
  const navigate = useNavigate();

  const [investigations, setInvestigations] = useState<InvestigationResponse[]>([]);
  const [invId, setInvId] = useState(searchParams.get("id") || "");
  const [candidates, setCandidates] = useState<RecoveryCandidateResponse[]>([]);
  const [candId, setCandId] = useState(searchParams.get("candidate") || "");
  const [ackRisks, setAckRisks] = useState(false);
  const [allowDepChanges, setAllowDepChanges] = useState(true);
  const [notes, setNotes] = useState("");
  const [applying, setApplying] = useState(false);
  const [txResult, setTxResult] = useState<TransactionResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    api.listInvestigations().then((rows) => {
      setInvestigations(rows);
      if (!invId && rows.length > 0) setInvId(rows[0].id);
    });
  }, []);

  useEffect(() => {
    if (!invId) return;
    Promise.all([api.getInvestigation(invId), api.getCandidates(invId)]).then(
      ([inv, list]) => {
        setCandidates(list);
        const preferred =
          searchParams.get("candidate") || inv.selected_candidate_id || list[0]?.id || "";
        setCandId(preferred);
      }
    );
  }, [invId]);

  const candidate = candidates.find((c) => c.id === candId) || null;

  const handleApply = async () => {
    if (!invId || !candidate) return;
    setApplying(true);
    setError(null);
    try {
      const tx = await api.approveRecovery(invId, {
        candidate_id: candidate.id,
        approved: true,
        acknowledge_risks: ackRisks,
        allow_dependency_spec_changes: allowDepChanges,
        notes: notes || undefined,
      });
      setTxResult(tx);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to apply recovery");
    } finally {
      setApplying(false);
    }
  };

  const handleCancel = async () => {
    if (!invId) return;
    await api.cancelInvestigation(invId);
    navigate(`/investigations/live?id=${invId}`);
  };

  return (
    <div className="max-w-5xl mx-auto space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div>
          <h1 className="text-xl font-semibold">Recovery Approval Gate</h1>
          <p className="text-sm text-zinc-500 dark:text-zinc-400">
            Review diffs, dependency changes, verification evidence, and risks before writing to the project.
          </p>
        </div>

        <select
          value={invId}
          onChange={(e) => setInvId(e.target.value)}
          className="px-3 py-1.5 text-sm rounded border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-900"
        >
          {investigations.map((i) => (
            <option key={i.id} value={i.id}>
              {i.project_name || i.project_id.slice(0, 8)} • {i.status} ({i.id.slice(0, 8)})
            </option>
          ))}
        </select>
      </div>

      {candidates.length > 0 && (
        <div className="flex items-center gap-2 text-xs">
          <span className="text-zinc-500">Selected Candidate:</span>
          <select
            value={candId}
            onChange={(e) => setCandId(e.target.value)}
            className="px-3 py-1.5 rounded border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-900"
          >
            {candidates.map((c) => (
              <option key={c.id} value={c.id}>
                #{c.rank_position} {c.title} ({c.verification_status})
              </option>
            ))}
          </select>
        </div>
      )}

      {!candidate ? (
        <div className="p-8 text-center text-sm text-zinc-500 border border-zinc-200 dark:border-zinc-800 rounded-lg">
          No candidate available for approval.
        </div>
      ) : (
        <div className="space-y-5">
          <div className="p-5 rounded-lg border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 space-y-4">
            <div className="flex items-center justify-between">
              <h2 className="text-base font-semibold">{candidate.title}</h2>
              <StatusBadge value={candidate.verification_status} />
            </div>
            <p className="text-xs text-zinc-500">{candidate.description}</p>

            {candidate.verification_status !== "Verified" && (
              <div className="p-3 rounded border border-amber-500/40 bg-amber-500/10 text-amber-700 dark:text-amber-300 text-xs flex items-start gap-2">
                <AlertTriangle className="w-4 h-4 shrink-0 mt-0.5" />
                <div>
                  <strong>Verification Notice:</strong> Status is{" "}
                  <code>{candidate.verification_status}</code>.{" "}
                  {candidate.verification_report?.summary}
                </div>
              </div>
            )}

            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
              <div className="p-3 rounded border border-zinc-200 dark:border-zinc-800">
                <div className="font-semibold mb-1">Dependency &amp; Command Changes</div>
                <div>
                  {candidate.dependency_changes.length > 0
                    ? candidate.dependency_changes.join(", ")
                    : "No dependency specification changes."}
                </div>
                {candidate.required_commands.length > 0 && (
                  <div className="mt-1 font-mono text-zinc-500">
                    Commands: {candidate.required_commands.join("; ")}
                  </div>
                )}
              </div>
              <div className="p-3 rounded border border-zinc-200 dark:border-zinc-800">
                <div className="font-semibold mb-1">Known Risks &amp; Rollback Plan</div>
                <div>{candidate.potential_side_effects}</div>
                <div className="mt-1 text-zinc-500">{candidate.rollback_procedure}</div>
              </div>
            </div>

            <div>
              <h3 className="text-xs font-semibold uppercase text-zinc-500 mb-2">
                Complete Unified File Diff
              </h3>
              <DiffViewer diff={candidate.unified_diff} />
            </div>

            <div className="pt-3 border-t border-zinc-200 dark:border-zinc-800 space-y-3 text-xs">
              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={ackRisks}
                  onChange={(e) => setAckRisks(e.target.checked)}
                />
                <span>
                  I have inspected the unified diff, verification evidence, and potential side effects, and explicitly approve applying these changes with automatic backup.
                </span>
              </label>

              <label className="flex items-center gap-2">
                <input
                  type="checkbox"
                  checked={allowDepChanges}
                  onChange={(e) => setAllowDepChanges(e.target.checked)}
                />
                <span>Allow patching dependency specification files (e.g. requirements.txt).</span>
              </label>

              <input
                type="text"
                value={notes}
                onChange={(e) => setNotes(e.target.value)}
                placeholder="Optional approval notes..."
                className="w-full px-3 py-2 rounded border border-zinc-300 dark:border-zinc-700 bg-transparent text-xs"
              />

              {error && (
                <div className="p-2.5 rounded bg-rose-500/10 text-rose-500">{error}</div>
              )}

              <div className="flex items-center gap-3">
                <button
                  type="button"
                  disabled={!ackRisks || applying}
                  onClick={handleApply}
                  className="inline-flex items-center gap-2 px-4 py-2 rounded-md bg-emerald-600 hover:bg-emerald-500 disabled:opacity-50 text-white text-sm font-medium"
                >
                  <ShieldCheck className="w-4 h-4" />
                  {applying ? "Backing up & Applying..." : "Approve & Apply Recovery"}
                </button>
                <button
                  type="button"
                  onClick={handleCancel}
                  className="inline-flex items-center gap-2 px-4 py-2 rounded-md border border-zinc-300 dark:border-zinc-700 hover:bg-zinc-100 dark:hover:bg-zinc-800 text-sm"
                >
                  <XCircle className="w-4 h-4" /> Reject &amp; Cancel
                </button>
              </div>
            </div>
          </div>

          {txResult && (
            <div className="p-4 rounded-lg border border-emerald-500/40 bg-emerald-500/10 space-y-2 text-xs">
              <div className="flex items-center gap-2 font-semibold text-sm text-emerald-700 dark:text-emerald-300">
                <CheckCircle2 className="w-4 h-4" />
                Transaction {txResult.id.slice(0, 8)} — {txResult.status}
              </div>
              <div>Backup Directory: <code className="font-mono">{txResult.backup_dir}</code></div>
              {txResult.post_verification && (
                <div>
                  Post-Verification: <StatusBadge value={txResult.post_verification.status} />{" "}
                  — {txResult.post_verification.summary}
                </div>
              )}
              <button
                type="button"
                onClick={() => navigate("/history")}
                className="mt-2 px-3 py-1.5 rounded bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-900 font-medium"
              >
                View in Recovery History
              </button>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
