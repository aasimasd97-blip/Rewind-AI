import type {
  DependencyGraphResponse,
  FileContentResponse,
  FileNode,
  InvestigationConstraints,
  InvestigationResponse,
  OperationalStatsResponse,
  ProjectResponse,
  RecoveryCandidateResponse,
  RecoveryMemoryItem,
  RollbackResponse,
  SettingsResponse,
  SystemHealthResponse,
  TransactionResponse,
  WorkflowLogEntry,
} from "../types/api";

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const res = await fetch(url, {
    ...init,
    headers: {
      ...(init?.body instanceof FormData ? {} : { "Content-Type": "application/json" }),
      ...(init?.headers || {}),
    },
  });
  if (!res.ok) {
    let detail = `HTTP ${res.status}`;
    try {
      const body = await res.json();
      detail = body.detail || JSON.stringify(body);
    } catch {
      detail = await res.text();
    }
    throw new Error(detail);
  }
  if (res.status === 204) {
    return undefined as T;
  }
  return res.json() as Promise<T>;
}

export const api = {
  // System
  getHealth: () => request<SystemHealthResponse>("/api/system/health"),
  getStats: () => request<OperationalStatsResponse>("/api/system/stats"),
  getSettings: () => request<SettingsResponse>("/api/system/settings"),
  updateSettings: (payload: Partial<SettingsResponse>) =>
    request<SettingsResponse>("/api/system/settings", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  // Projects
  listProjects: () => request<ProjectResponse[]>("/api/projects"),
  getProject: (id: string) => request<ProjectResponse>(`/api/projects/${id}`),
  getProjectTree: (id: string) => request<FileNode>(`/api/projects/${id}/tree`),
  getProjectFile: (id: string, path: string) =>
    request<FileContentResponse>(
      `/api/projects/${id}/file?path=${encodeURIComponent(path)}`
    ),
  getProjectGraph: (id: string) =>
    request<DependencyGraphResponse>(`/api/projects/${id}/graph`),
  importLocal: (directory_path: string, name?: string) =>
    request<ProjectResponse>("/api/projects/import/local", {
      method: "POST",
      body: JSON.stringify({ directory_path, name: name || null }),
    }),
  importZip: (file: File, name?: string) => {
    const fd = new FormData();
    fd.append("file", file);
    if (name) fd.append("name", name);
    return request<ProjectResponse>("/api/projects/import/zip", {
      method: "POST",
      body: fd,
    });
  },
  importGit: (repo_url: string, authorized: boolean, branch?: string, name?: string) =>
    request<ProjectResponse>("/api/projects/import/git", {
      method: "POST",
      body: JSON.stringify({
        repo_url,
        authorized,
        branch: branch || null,
        name: name || null,
      }),
    }),
  deleteProject: (id: string) =>
    request<void>(`/api/projects/${id}`, { method: "DELETE" }),

  // Investigations
  listInvestigations: () => request<InvestigationResponse[]>("/api/investigations"),
  getInvestigation: (id: string) =>
    request<InvestigationResponse>(`/api/investigations/${id}`),
  createInvestigation: (payload: {
    project_id: string;
    failing_command?: string;
    error_traceback?: string;
    log_excerpt?: string;
    problem_description?: string;
    constraints: InvestigationConstraints;
  }) =>
    request<InvestigationResponse>("/api/investigations", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  cancelInvestigation: (id: string) =>
    request<InvestigationResponse>(`/api/investigations/${id}/cancel`, {
      method: "POST",
    }),
  resumeInvestigation: (id: string) =>
    request<InvestigationResponse>(`/api/investigations/${id}/resume`, {
      method: "POST",
    }),
  getLogs: (id: string) =>
    request<WorkflowLogEntry[]>(`/api/investigations/${id}/logs`),
  getCandidates: (id: string) =>
    request<RecoveryCandidateResponse[]>(`/api/investigations/${id}/candidates`),
  selectCandidate: (investigationId: string, candidateId: string) =>
    request<InvestigationResponse>(
      `/api/investigations/${investigationId}/candidates/select`,
      {
        method: "POST",
        body: JSON.stringify({ candidate_id: candidateId }),
      }
    ),
  approveRecovery: (
    investigationId: string,
    payload: {
      candidate_id: string;
      approved: boolean;
      acknowledge_risks: boolean;
      allow_dependency_spec_changes: boolean;
      notes?: string;
    }
  ) =>
    request<TransactionResponse>(`/api/investigations/${investigationId}/approve`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Transactions & Rollback
  listTransactions: () => request<TransactionResponse[]>("/api/transactions"),
  rollbackTransaction: (transactionId: string, reason?: string) =>
    request<RollbackResponse>(`/api/transactions/${transactionId}/rollback`, {
      method: "POST",
      body: JSON.stringify({ reason: reason || "User requested rollback" }),
    }),

  // Recovery Memory
  searchMemory: (q?: string) =>
    request<{ items: RecoveryMemoryItem[]; total: number }>(
      `/api/memory${q ? `?q=${encodeURIComponent(q)}` : ""}`
    ),
  deleteMemory: (id: string) =>
    request<void>(`/api/memory/${id}`, { method: "DELETE" }),
};

export function subscribeInvestigationEvents(
  investigationId: string,
  onEvent: (event: Record<string, unknown>) => void
): () => void {
  const es = new EventSource(`/api/investigations/${investigationId}/events`);
  const handler = (ev: MessageEvent) => {
    try {
      onEvent(JSON.parse(ev.data));
    } catch {
      // ignore non-json ping
    }
  };
  es.addEventListener("state_change", handler);
  es.addEventListener("log", handler);
  return () => es.close();
}
