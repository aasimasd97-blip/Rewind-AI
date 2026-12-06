import React, { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { Check, ShieldCheck, X } from "lucide-react";
import { DiffViewer } from "../components/DiffViewer";
import { StatusBadge } from "../components/StatusBadge";
import { api } from "../services/api";
import type { InvestigationResponse, RecoveryCandidateResponse } from "../types/api";

export const RecoveryLaboratoryPage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const [investigations, setInvestigations] = useState<InvestigationResponse[]>([]);
  const [invId, setInvId] = useState(searchParams.get("id") || "");
  const [candidates, setCandidates] = useState<RecoveryCandidateResponse[]>([]);
  const [activeCandId, setActiveCandId] = useState<string | null>(null);

  useEffect(() => {
    api.listInvestigations().then((rows) => {
      setInvestigations(rows);
      if (!invId && rows.length > 0) setInvId(rows[0].id);
    });
  }, []);

  useEffect(() => {
    if (!invId) return;
    setSearchParams({ id: invId });
    api.getCandidates(invId).then((list) => {
      setCandidates(list);
      if (list.length > 0) setActiveCandId(list[0].id);
    });
  }, [invId]);

  const active = candidates.find((c) => c.id === activeCandId) || candidates[0] || null;

  const handleSelectForApproval = async (candId: string) => {
    await api.selectCandidate(invId, candId);
    navigate(`/approval?id=${invId}&candidate=${candId}`);
  };

  return (
    <div className="max-w-7xl mx-auto space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <h1 className="text-xl font-semibold">Recovery Laboratory</h1>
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

        {active && (
          <button
            type="button"
            onClick={() => handleSelectForApproval(active.id)}
            className="inline-flex items-center gap-2 px-3.5 py-2 rounded-md bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-medium"
          >
            <ShieldCheck className="w-4 h-4" /> Proceed to Approval
          </button>
        )}
      </div>

      {candidates.length === 0 ? (
        <div className="p-8 text-center text-sm text-zinc-500 border border-zinc-200 dark:border-zinc-800 rounded-lg">
          No recovery candidates generated for this investigation yet.
        </div>
      ) : (
        <>
          {/* Side-by-side comparison table */}
          <div className="rounded-lg border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="border-b border-zinc-200 dark:border-zinc-800 text-zinc-500 uppercase">
                <tr>
                  <th className="px-4 py-2.5">Rank</th>
                  <th className="px-4 py-2.5">Candidate</th>
                  <th className="px-4 py-2.5">Execution</th>
                  <th className="px-4 py-2.5">Verification</th>
                  <th className="px-4 py-2.5">Footprint</th>
                  <th className="px-4 py-2.5">Duration</th>
                  <th className="px-4 py-2.5">Score</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-200 dark:divide-zinc-800">
                {candidates.map((c) => (
                  <tr
                    key={c.id}
                    onClick={() => setActiveCandId(c.id)}
                    className={`cursor-pointer ${
                      active?.id === c.id
                        ? "bg-indigo-600/10"
                        : "hover:bg-zinc-50 dark:hover:bg-zinc-800/50"
                    }`}
                  >
                    <td className="px-4 py-2.5 font-mono font-semibold">#{c.rank_position}</td>
                    <td className="px-4 py-2.5 font-medium">{c.title}</td>
                    <td className="px-4 py-2.5">
                      <StatusBadge value={c.execution_status} />
                    </td>
                    <td className="px-4 py-2.5">
                      <StatusBadge value={c.verification_status} />
                    </td>
                    <td className="px-4 py-2.5 font-mono">
                      {c.changed_files_count}f / {c.changed_lines_count}L
                    </td>
                    <td className="px-4 py-2.5 font-mono">{c.duration_ms}ms</td>
                    <td className="px-4 py-2.5 font-mono">{c.rank_score}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>

          {active && (
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
              <div className="p-4 rounded-lg border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 space-y-3">
                <div className="flex items-center justify-between">
                  <h2 className="text-sm font-semibold">{active.title}</h2>
                  <StatusBadge value={active.verification_status} />
                </div>
                <p className="text-xs text-zinc-500">{active.description}</p>

                <div className="text-xs space-y-1">
                  <div>
                    <span className="font-semibold">Hypothesis:</span> {active.hypothesis_id}
                  </div>
                  <div>
                    <span className="font-semibold">Evidence Cited:</span>{" "}
                    {active.supporting_evidence_ids.join(", ") || "None"}
                  </div>
                  <div>
                    <span className="font-semibold">Side Effects:</span>{" "}
                    {active.potential_side_effects}
                  </div>
                </div>

                <div>
                  <h3 className="text-xs font-semibold uppercase text-zinc-500 mb-2">
                    Deterministic Verification Checks
                  </h3>
                  <div className="space-y-1.5">
                    {active.verification_report?.checks.map((chk, idx) => (
                      <div
                        key={idx}
                        className="p-2 rounded border border-zinc-200 dark:border-zinc-800 text-xs flex items-start gap-2"
                      >
                        {chk.passed ? (
                          <Check className="w-4 h-4 text-emerald-500 shrink-0" />
                        ) : (
                          <X className="w-4 h-4 text-rose-500 shrink-0" />
                        )}
                        <div>
                          <div className="font-mono font-medium">{chk.check_name}</div>
                          <div className="text-zinc-500">{chk.details}</div>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>

                <div>
                  <h3 className="text-xs font-semibold uppercase text-zinc-500 mb-1">
                    Ranking Evidence
                  </h3>
                  <ul className="list-disc pl-4 text-xs text-zinc-500 space-y-0.5">
                    {active.rank_reasons.map((r, i) => (
                      <li key={i}>{r}</li>
                    ))}
                  </ul>
                </div>
              </div>

              <div className="space-y-4">
                <div>
                  <h3 className="text-xs font-semibold uppercase text-zinc-500 mb-2">
                    Unified File Diff
                  </h3>
                  <DiffViewer diff={active.unified_diff} />
                </div>

                <div>
                  <h3 className="text-xs font-semibold uppercase text-zinc-500 mb-2">
                    Sandbox Execution Output
                  </h3>
                  <pre className="p-3 rounded bg-zinc-950 text-zinc-200 font-mono text-[11px] max-h-56 overflow-auto border border-zinc-800">
                    {active.execution_logs || "No execution logs captured."}
                  </pre>
                </div>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
};
