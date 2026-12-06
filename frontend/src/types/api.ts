export type WorkflowState =
  | "CREATED"
  | "IMPORTING"
  | "ANALYZING"
  | "REPRODUCING"
  | "COLLECTING_EVIDENCE"
  | "INVESTIGATING"
  | "PLANNING"
  | "TESTING_CANDIDATES"
  | "VERIFYING"
  | "AWAITING_APPROVAL"
  | "APPLYING"
  | "POST_VERIFICATION"
  | "COMPLETED"
  | "FAILED"
  | "CANCELLED"
  | "ROLLED_BACK";

export type VerificationStatus =
  | "Verified"
  | "Partially verified"
  | "Failed"
  | "Timed out"
  | "Blocked"
  | "Not reproducible"
  | "Insufficient verification";

export interface DependencyItem {
  name: string;
  specifier: string;
  source: string;
  pinned: boolean;
}

export interface GitCommitSummary {
  sha: string;
  short_sha: string;
  author: string;
  message: string;
  committed_at: string;
  files_changed: string[];
}

export interface GraphNode {
  id: string;
  label: string;
  node_type: "module" | "external" | "entry" | "test";
  file_path?: string | null;
}

export interface GraphEdge {
  id: string;
  source: string;
  target: string;
  relation: string;
}

export interface DependencyGraphResponse {
  project_id: string;
  nodes: GraphNode[];
  edges: GraphEdge[];
  circular_dependencies: string[][];
}

export interface ProjectIntelligenceReport {
  project_name: string;
  project_type: string;
  detected_framework: string;
  programming_language: string;
  entry_point: string | null;
  suggested_commands: string[];
  dependency_inventory: DependencyItem[];
  test_inventory: string[];
  config_files: string[];
  env_templates: string[];
  excluded_items_count: number;
  excluded_secrets_count: number;
  health_observations: string[];
  git_available: boolean;
  git_branch: string | null;
  git_dirty: boolean;
  git_status_files: string[];
  recent_commits: GitCommitSummary[];
  file_count: number;
  python_file_count: number;
  syntax_errors: Array<{ file: string; line: number; offset: number; message: string }>;
  circular_imports: string[][];
  internal_dependency_graph: DependencyGraphResponse | null;
}

export interface ProjectResponse {
  id: string;
  name: string;
  source_type: string;
  source_path: string;
  workspace_path: string;
  language: string;
  framework: string;
  project_type: string;
  entry_point: string | null;
  snapshot_hash: string;
  intelligence: ProjectIntelligenceReport;
  created_at: string;
  updated_at: string;
}

export interface FileNode {
  path: string;
  name: string;
  is_dir: boolean;
  size_bytes: number;
  sha256?: string | null;
  children: FileNode[];
}

export interface FileContentResponse {
  project_id: string;
  relative_path: string;
  content: string;
  redacted: boolean;
  sha256: string;
  size_bytes: number;
}

export interface InvestigationConstraints {
  timeout_seconds: number;
  max_candidates: number;
  max_parallel_candidates: number;
  allow_network_install: boolean;
  approved_command: boolean;
  preferred_model?: string | null;
  run_git_bisect: boolean;
}

export interface ReproductionResult {
  reproduced: boolean;
  status: string;
  command: string | null;
  exit_code: number | null;
  stdout: string;
  stderr: string;
  traceback: string | null;
  duration_ms: number;
  timed_out: boolean;
  isolation_mode: string;
  blocked_reason: string | null;
  runtime_metadata: Record<string, unknown>;
}

export interface EvidenceItem {
  evidence_id: string;
  source: string;
  line_number: number | null;
  observation: string;
  category: string;
  error_type: string | null;
  timestamp: string;
  raw_snippet: string | null;
}

export interface RootCauseHypothesis {
  hypothesis_id: string;
  cause_description: string;
  supporting_evidence_ids: string[];
  contradictory_evidence: string[];
  proposed_verification_method: string;
  investigation_status: string;
  affected_files: string[];
  related_dependencies: string[];
  triggering_change: string | null;
  confidence_source: string;
}

export interface TimelineEvent {
  event_id: string;
  timestamp: string;
  event_type: string;
  title: string;
  description: string;
  metadata: Record<string, unknown>;
}

export interface InvestigationMetrics {
  investigation_duration_ms: number;
  reproduction_duration_ms: number;
  candidate_execution_total_ms: number;
  llm_requests: number;
  llm_prompt_tokens: number;
  llm_completion_tokens: number;
  llm_total_tokens: number;
  verified_candidates_count: number;
  failed_candidates_count: number;
}

export interface InvestigationResponse {
  id: string;
  project_id: string;
  project_name: string | null;
  status: WorkflowState;
  failing_command: string | null;
  error_traceback: string | null;
  log_excerpt: string | null;
  problem_description: string | null;
  constraints: InvestigationConstraints;
  reproduction: ReproductionResult | null;
  evidence: EvidenceItem[];
  hypotheses: RootCauseHypothesis[];
  timeline: TimelineEvent[];
  metrics: InvestigationMetrics;
  selected_candidate_id: string | null;
  checkpoint_stage: string | null;
  error_message: string | null;
  cancel_requested: boolean;
  created_at: string;
  updated_at: string;
  completed_at: string | null;
}

export interface WorkflowLogEntry {
  id: number;
  stage: string;
  level: string;
  message: string;
  details: Record<string, unknown>;
  timestamp: string;
}

export interface VerificationCheckResult {
  check_name: string;
  passed: boolean;
  required: boolean;
  details: string;
  output: string;
  duration_ms: number;
}

export interface VerificationReport {
  status: VerificationStatus;
  original_failure_resolved: boolean;
  mandatory_checks_passed: boolean;
  regression_failures_count: number;
  unexpected_modifications: string[];
  checks: VerificationCheckResult[];
  baseline_exit_code: number | null;
  candidate_exit_code: number | null;
  summary: string;
}

export interface TypedRecoveryAction {
  action_type: string;
  target_file: string;
  description: string;
  search_text?: string | null;
  replace_text?: string | null;
  new_content?: string | null;
  package_name?: string | null;
  version_spec?: string | null;
  git_commit_sha?: string | null;
}

export interface RecoveryCandidateResponse {
  id: string;
  investigation_id: string;
  title: string;
  description: string;
  hypothesis_id: string;
  supporting_evidence_ids: string[];
  actions: TypedRecoveryAction[];
  unified_diff: string;
  proposed_files: string[];
  dependency_changes: string[];
  required_commands: string[];
  expected_result: string;
  potential_side_effects: string;
  rollback_procedure: string;
  execution_status: string;
  verification_status: VerificationStatus;
  execution_logs: string;
  verification_report: VerificationReport | null;
  rank_score: number;
  rank_position: number;
  rank_reasons: string[];
  duration_ms: number;
  changed_files_count: number;
  changed_lines_count: number;
  created_at: string;
  updated_at: string;
}

export interface TransactionResponse {
  id: string;
  investigation_id: string;
  project_id: string;
  candidate_id: string;
  status: string;
  approved_by_user: boolean;
  approval_timestamp: string | null;
  original_snapshot_hash: string;
  backup_dir: string;
  original_file_hashes: Record<string, string>;
  modified_file_hashes: Record<string, string>;
  created_files: string[];
  removed_files: string[];
  applied_changes: Array<Record<string, unknown>>;
  post_verification: VerificationReport | null;
  rollback_reason: string | null;
  rolled_back_at: string | null;
  created_at: string;
}

export interface RollbackResponse {
  transaction_id: string;
  status: string;
  restored_files: string[];
  removed_created_files: string[];
  conflicts: string[];
  message: string;
}

export interface RecoveryMemoryItem {
  id: string;
  error_signature: string;
  error_type: string;
  project_type: string;
  framework: string;
  dependency_versions: Record<string, string>;
  root_cause_summary: string;
  evidence_summary: string;
  recovery_strategy: Record<string, unknown>;
  verification_results: Record<string, unknown>;
  outcome: string;
  duration_ms: number;
  source_investigation_id: string | null;
  created_at: string;
}

export interface DockerStatusResponse {
  available: boolean;
  daemon_running: boolean;
  image_present: boolean;
  image_name: string;
  message: string;
  setup_guide: string[];
}

export interface GroqStatusResponse {
  configured: boolean;
  api_key_present: boolean;
  available_models: string[];
  selected_model: string;
  fallback_model: string;
  status_message: string;
}

export interface SystemHealthResponse {
  status: string;
  version: string;
  python_version: string;
  git_available: boolean;
  docker: DockerStatusResponse;
  groq: GroqStatusResponse;
  read_only_mode: boolean;
}

export interface SettingsResponse {
  groq_default_model: string;
  groq_fallback_model: string;
  sandbox_timeout_seconds: number;
  sandbox_memory_limit: string;
  sandbox_cpu_quota: number;
  max_recovery_attempts: number;
  max_parallel_candidates: number;
  allow_sandbox_network: boolean;
  redact_secrets: boolean;
  retention_days: number;
}

export interface OperationalStatsResponse {
  total_projects: number;
  total_investigations: number;
  verified_recoveries: number;
  failed_recoveries: number;
  rolled_back_recoveries: number;
  active_investigations: number;
  avg_investigation_duration_ms: number;
  avg_reproduction_duration_ms: number;
  total_llm_requests: number;
  total_llm_tokens: number;
  memory_entries_count: number;
}
