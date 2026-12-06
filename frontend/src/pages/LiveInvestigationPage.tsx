import React, { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { FlaskConical, Play, StopCircle } from "lucide-react";
import { StatusBadge } from "../components/StatusBadge";
import { api, subscribeInvestigationEvents } from "../services/api";
import type { InvestigationResponse, WorkflowLogEntry } from "../types/api";

const STAGES = [
  "ANALYZING",
  "REPRODUCING",
  "COLLECTING_EVIDENCE",
  "INVESTIGATING",
  "PLANNING",
  "TESTING_CANDIDATES",
  "VERIFYING",
  "AWAITING_APPROVAL",
];

export const LiveInvestigationPage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const [list, setList] = useState<InvestigationResponse[]>([]);
  const [selectedId, setSelectedId] = useState(searchParams.get("id") || "");
  const [inv, setInv] = useState<InvestigationResponse | null>(null);
  const [logs, setLogs] = useState<WorkflowLogEntry[]>([]);

  const loadInvestigation = async (id: string) => {
    const [detail, logEntries] = await Promise.all([
      api.getInvestigation(id),
      api.getLogs(id),
    ]);
    setInv(detail);
    setLogs(logEntries);
  };

  useEffect(() => {
    api.listInvestigations().then((rows) => {
      setList(rows);
      if (!selectedId && rows.length > 0) {
        setSelectedId(rows[0].id);
      }
    });
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    setSearchParams({ id: selectedId });
    loadInvestigation(selectedId);

    const unsub = subscribeInvestigationEvents(selectedId, () => {
      loadInvestigation(selectedId);
    });
    const poll = setInterval(() => {
      loadInvestigation(selectedId);
    }, 3000);
    return () => {
      unsub();
      clearInterval(poll);
    };
  }, [selectedId]);

  if (list.length === 0) {
    return (
      <div className="p-8 text-center text-sm text-zinc-500">
        No investigations found. Start one from New Investigation.
      </div>
    );
  }

  return (
    <div className="max-w-7xl mx-auto space-y-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <h1 className="text-xl font-semibold">Live Investigation</h1>
          <select
            value={selectedId}
            onChange={(e) => setSelectedId(e.target.value)}
            className="px-3 py-1.5 text-sm rounded border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-900"
          >
            {list.map((item) => (
              <option key={item.id} value={item.id}>
                {item.project_name || item.project_id.slice(0, 8)} • {item.status} (
                {item.id.slice(0, 8)})
              </option>
            ))}
          </select>
          {inv && <StatusBadge value={inv.status} />}
        </div>

        {inv && (
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => api.cancelInvestigation(inv.id).then(() => loadInvestigation(inv.id))}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs rounded border border-rose-500/40 text-rose-500 hover:bg-rose-500/10"
            >
              <StopCircle className="w-3.5 h-3.5" /> Cancel
            </button>
            <button
              type="button"
              onClick={() => api.resumeInvestigation(inv.id).then(() => loadInvestigation(inv.id))}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs rounded border border-zinc-300 dark:border-zinc-700 hover:bg-zinc-100 dark:hover:bg-zinc-800"
            >
              <Play className="w-3.5 h-3.5" /> Resume / Re-run
            </button>
            <button
              type="button"
              onClick={() => navigate(`/laboratory?id=${inv.id}`)}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs rounded bg-indigo-600 text-white hover:bg-indigo-500"
            >
              <FlaskConical className="w-3.5 h-3.5" /> Open Recovery Lab
            </button>
          </div>
        )}
      </div>

      {/* Stage Stepper */}
      {inv && (
        <div className="p-4 rounded-lg border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 overflow-x-auto">
          <div className="flex items-center gap-2 min-w-max">
            {STAGES.map((st, idx) => {
              const activeIdx = STAGES.indexOf(inv.status);
              const done =
                inv.status === "COMPLETED" ||
                (activeIdx >= 0 && idx < activeIdx) ||
                inv.status === "AWAITING_APPROVAL";
              const current = inv.status === st;
              return (
                <div
                  key={st}
                  className={`px-2.5 py-1.5 rounded text-[11px] font-mono border ${
                    current
                      ? "bg-indigo-600 text-white border-indigo-500"
                      : done
                      ? "bg-emerald-500/15 text-emerald-600 dark:text-emerald-300 border-emerald-500/30"
                      : "border-zinc-200 dark:border-zinc-800 text-zinc-500"
                  }`}
                >
                  {idx + 1}. {st}
                </div>
              );
            })}
          </div>
        </div>
      )}

      {inv && (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          {/* Reproduction + Live Logs */}
          <div className="p-4 rounded-lg border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 space-y-3">
            <h2 className="text-sm font-semibold">Failure Reproduction &amp; Terminal Output</h2>
            {inv.reproduction ? (
              <div className="space-y-2 text-xs">
                <div className="flex flex-wrap gap-2 items-center">
                  <StatusBadge value={inv.reproduction.status} />
                  <span className="font-mono">{inv.reproduction.command}</span>
                  <span className="text-zinc-500">
                    exit={String(inv.reproduction.exit_code)} • {inv.reproduction.duration_ms}ms
                  </span>
                </div>
                {inv.reproduction.blocked_reason && (
                  <div className="p-2.5 rounded bg-amber-500/10 border border-amber-500/30 text-amber-700 dark:text-amber-300">
                    {inv.reproduction.blocked_reason}
                  </div>
                )}
                {(inv.reproduction.stderr || inv.reproduction.stdout) && (
                  <pre className="p-2.5 rounded bg-zinc-950 text-zinc-200 font-mono text-[11px] max-h-48 overflow-auto">
                    {inv.reproduction.stderr || inv.reproduction.stdout}
                  </pre>
                )}
              </div>
            ) : (
              <div className="text-xs text-zinc-500">Waiting for reproduction step...</div>
            )}

            <h3 className="text-xs font-semibold uppercase text-zinc-500 pt-2">
              Workflow Event Log
            </h3>
            <div className="bg-zinc-950 text-zinc-200 rounded p-2.5 max-h-56 overflow-y-auto font-mono text-[11px] space-y-1">
              {logs.map((l) => (
                <div key={l.id}>
                  <span className="text-zinc-500">[{l.stage}]</span>{" "}
                  <span
                    className={
                      l.level === "ERROR"
                        ? "text-rose-400"
                        : l.level === "WARNING"
                        ? "text-amber-300"
                        : "text-emerald-300"
                    }
                  >
                    {l.message}
                  </span>
                </div>
              ))}
            </div>
          </div>

          {/* Evidence & Hypotheses */}
          <div className="p-4 rounded-lg border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 space-y-4">
            <div>
              <h2 className="text-sm font-semibold mb-2">
                Collected Evidence ({inv.evidence.length})
              </h2>
              <div className="space-y-2 max-h-56 overflow-y-auto">
                {inv.evidence.map((ev) => (
                  <div
                    key={ev.evidence_id}
                    className="p-2.5 rounded border border-zinc-200 dark:border-zinc-800 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono font-semibold text-indigo-500">
                        {ev.evidence_id} • {ev.category}
                      </span>
                      <span className="font-mono text-zinc-500">
                        {ev.source}
                        {ev.line_number ? `:${ev.line_number}` : ""}
                      </span>
                    </div>
                    <div className="mt-1">{ev.observation}</div>
                  </div>
                ))}
              </div>
            </div>

            <div>
              <h2 className="text-sm font-semibold mb-2">
                Root-Cause Hypotheses ({inv.hypotheses.length})
              </h2>
              <div className="space-y-2 max-h-56 overflow-y-auto">
                {inv.hypotheses.map((h) => (
                  <div
                    key={h.hypothesis_id}
                    className="p-2.5 rounded border border-zinc-200 dark:border-zinc-800 text-xs space-y-1"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-mono font-semibold">{h.hypothesis_id}</span>
                      <div className="flex items-center gap-1.5">
                        <span className="text-[11px] text-zinc-500">{h.confidence_source}</span>
                        <StatusBadge value={h.investigation_status} />
                      </div>
                    </div>
                    <div>{h.cause_description}</div>
                    <div className="text-[11px] text-zinc-500">
                      Evidence: {h.supporting_evidence_ids.join(", ") || "none"}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Digital Failure Timeline */}
      {inv && (
        <div className="p-4 rounded-lg border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900">
          <h2 className="text-sm font-semibold mb-3">Digital Failure Timeline</h2>
          <div className="space-y-2 max-h-64 overflow-y-auto">
            {inv.timeline.map((t) => (
              <div
                key={t.event_id}
                className="flex items-start gap-3 text-xs border-l-2 border-indigo-500/40 pl-3 py-1"
              >
                <span className="font-mono text-zinc-500 shrink-0">
                  {new Date(t.timestamp).toLocaleTimeString()}
                </span>
                <div>
                  <div className="font-medium">{t.title}</div>
                  <div className="text-zinc-500">{t.description}</div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
};
