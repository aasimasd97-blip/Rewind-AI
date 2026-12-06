import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import App from "../App";

const mockFetch = vi.fn();

describe("Rewind AI Frontend", () => {
  beforeEach(() => {
    vi.resetAllMocks();
    globalThis.fetch = mockFetch as unknown as typeof fetch;

    mockFetch.mockImplementation((url: string) => {
      if (url.includes("/api/system/health")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              status: "ok",
              version: "1.0.0",
              python_version: "3.13.5",
              git_available: true,
              read_only_mode: true,
              docker: {
                available: false,
                daemon_running: false,
                image_present: false,
                image_name: "rewind-ai-sandbox:latest",
                message: "Docker unavailable",
                setup_guide: ["Install Docker Desktop"],
              },
              groq: {
                configured: false,
                api_key_present: false,
                available_models: [],
                selected_model: "",
                fallback_model: "",
                status_message: "Deterministic mode",
              },
            }),
            { status: 200 }
          )
        );
      }
      if (url.includes("/api/system/stats")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              total_projects: 1,
              total_investigations: 1,
              verified_recoveries: 1,
              failed_recoveries: 0,
              rolled_back_recoveries: 0,
              active_investigations: 0,
              avg_investigation_duration_ms: 120,
              avg_reproduction_duration_ms: 40,
              total_llm_requests: 0,
              total_llm_tokens: 0,
              memory_entries_count: 1,
            }),
            { status: 200 }
          )
        );
      }
      if (url.includes("/api/projects")) {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              {
                id: "proj-1",
                name: "demo-app",
                source_type: "local",
                source_path: "C:/demo",
                workspace_path: "C:/ws",
                language: "Python",
                framework: "Python Standard",
                project_type: "python_application",
                entry_point: "main.py",
                snapshot_hash: "abc123",
                intelligence: {
                  project_name: "demo-app",
                  project_type: "python_application",
                  detected_framework: "Python Standard",
                  programming_language: "Python",
                  entry_point: "main.py",
                  suggested_commands: ["python main.py"],
                  dependency_inventory: [],
                  test_inventory: ["test_main.py"],
                  config_files: [],
                  env_templates: [],
                  excluded_items_count: 0,
                  excluded_secrets_count: 0,
                  health_observations: [],
                  git_available: false,
                  git_branch: null,
                  git_dirty: false,
                  git_status_files: [],
                  recent_commits: [],
                  file_count: 2,
                  python_file_count: 2,
                  syntax_errors: [],
                  circular_imports: [],
                  internal_dependency_graph: {
                    project_id: "proj-1",
                    nodes: [],
                    edges: [],
                    circular_dependencies: [],
                  },
                },
                created_at: new Date().toISOString(),
                updated_at: new Date().toISOString(),
              },
            ]),
            { status: 200 }
          )
        );
      }
      if (url.includes("/candidates")) {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              {
                id: "cand-1",
                investigation_id: "inv-1",
                title: "Fix import typo",
                description: "Replace compute_totl with compute_total",
                hypothesis_id: "HYP-001",
                supporting_evidence_ids: ["EV-001"],
                actions: [],
                unified_diff: "--- a/main.py\n+++ b/main.py\n-from pricing import compute_totl\n+from pricing import compute_total",
                proposed_files: ["main.py"],
                dependency_changes: [],
                required_commands: [],
                expected_result: "Import succeeds",
                potential_side_effects: "None",
                rollback_procedure: "Restore backup",
                execution_status: "COMPLETED",
                verification_status: "Verified",
                execution_logs: "$ python main.py\nTotal: 33.0",
                verification_report: {
                  status: "Verified",
                  original_failure_resolved: true,
                  mandatory_checks_passed: true,
                  regression_failures_count: 0,
                  unexpected_modifications: [],
                  checks: [
                    {
                      check_name: "original_command_execution",
                      passed: true,
                      required: true,
                      details: "Exited with 0",
                      output: "",
                      duration_ms: 25,
                    },
                  ],
                  baseline_exit_code: 1,
                  candidate_exit_code: 0,
                  summary: "All checks passed",
                },
                rank_score: 1435,
                rank_position: 1,
                rank_reasons: ["Verification status: Verified"],
                duration_ms: 35,
                changed_files_count: 1,
                changed_lines_count: 2,
                created_at: new Date().toISOString(),
                updated_at: new Date().toISOString(),
              },
            ]),
            { status: 200 }
          )
        );
      }
      if (url.includes("/api/investigations")) {
        return Promise.resolve(
          new Response(
            JSON.stringify([
              {
                id: "inv-1",
                project_id: "proj-1",
                project_name: "demo-app",
                status: "AWAITING_APPROVAL",
                failing_command: "python main.py",
                error_traceback: null,
                log_excerpt: null,
                problem_description: null,
                constraints: {
                  timeout_seconds: 60,
                  max_candidates: 3,
                  max_parallel_candidates: 2,
                  allow_network_install: false,
                  approved_command: false,
                  run_git_bisect: false,
                },
                reproduction: null,
                evidence: [],
                hypotheses: [],
                timeline: [],
                metrics: {
                  investigation_duration_ms: 100,
                  reproduction_duration_ms: 30,
                  candidate_execution_total_ms: 40,
                  llm_requests: 0,
                  llm_prompt_tokens: 0,
                  llm_completion_tokens: 0,
                  llm_total_tokens: 0,
                  verified_candidates_count: 1,
                  failed_candidates_count: 0,
                },
                selected_candidate_id: "cand-1",
                checkpoint_stage: "AWAITING_APPROVAL",
                error_message: null,
                cancel_requested: false,
                created_at: new Date().toISOString(),
                updated_at: new Date().toISOString(),
                completed_at: null,
              },
            ]),
            { status: 200 }
          )
        );
      }
      if (url.includes("/api/memory")) {
        return Promise.resolve(
          new Response(JSON.stringify({ items: [], total: 0 }), { status: 200 })
        );
      }
      if (url.includes("/api/transactions")) {
        return Promise.resolve(new Response(JSON.stringify([]), { status: 200 }));
      }
      if (url.includes("/api/system/settings")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              groq_default_model: "",
              groq_fallback_model: "",
              sandbox_timeout_seconds: 60,
              sandbox_memory_limit: "512m",
              sandbox_cpu_quota: 50000,
              max_recovery_attempts: 4,
              max_parallel_candidates: 2,
              allow_sandbox_network: false,
              redact_secrets: true,
              retention_days: 30,
            }),
            { status: 200 }
          )
        );
      }
      return Promise.resolve(new Response("{}", { status: 200 }));
    });
  });

  it("renders dashboard, projects, and navigates across pages", async () => {
    render(<App />);
    await waitFor(() => {
      expect(screen.getByText("Operations Dashboard")).toBeInTheDocument();
      expect(screen.getByText("demo-app")).toBeInTheDocument();
    });

    // Navigate to Recovery Laboratory
    fireEvent.click(screen.getByText("Recovery Laboratory"));
    await waitFor(() => {
      expect(screen.getAllByText("Fix import typo").length).toBeGreaterThanOrEqual(1);
      expect(screen.getByText("Proceed to Approval")).toBeInTheDocument();
    });

    // Proceed to Recovery Approval and verify explicit approval checkbox gating
    fireEvent.click(screen.getByText("Proceed to Approval"));
    await waitFor(() => {
      expect(screen.getByText("Recovery Approval Gate")).toBeInTheDocument();
    });
    const applyBtn = screen.getByRole("button", { name: /Approve & Apply Recovery/i });
    expect(applyBtn).toBeDisabled();

    // Navigate to New Investigation and verify command suggestion chips render
    fireEvent.click(screen.getByText("New Investigation"));
    await waitFor(() => {
      expect(screen.getByText("New Failure Investigation")).toBeInTheDocument();
      expect(screen.getByText("python main.py")).toBeInTheDocument();
    });
  });

  it("displays API error cleanly on failed project import", async () => {
    mockFetch.mockImplementation((url: string, init?: RequestInit) => {
      if (url.includes("/api/projects/import/local") && init?.method === "POST") {
        return Promise.resolve(
          new Response(JSON.stringify({ detail: "Local directory does not exist" }), {
            status: 404,
          })
        );
      }
      if (url.includes("/api/system/health")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              status: "ok",
              version: "1.0.0",
              python_version: "3.13.5",
              git_available: true,
              read_only_mode: true,
              docker: { available: false, daemon_running: false, image_present: false, image_name: "x", message: "off", setup_guide: [] },
              groq: { configured: false, api_key_present: false, available_models: [], selected_model: "", fallback_model: "", status_message: "off" },
            }),
            { status: 200 }
          )
        );
      }
      if (url.includes("/api/system/stats")) {
        return Promise.resolve(
          new Response(
            JSON.stringify({
              total_projects: 0, total_investigations: 0, verified_recoveries: 0,
              failed_recoveries: 0, rolled_back_recoveries: 0, active_investigations: 0,
              avg_investigation_duration_ms: 0, avg_reproduction_duration_ms: 0,
              total_llm_requests: 0, total_llm_tokens: 0, memory_entries_count: 0,
            }),
            { status: 200 }
          )
        );
      }
      return Promise.resolve(new Response(JSON.stringify([]), { status: 200 }));
    });

    window.history.pushState({}, "", "/");
    render(<App />);
    await waitFor(() => {
      expect(screen.getByText("Import Software Project")).toBeInTheDocument();
    });
    const input = screen.getByPlaceholderText("C:\\path\\to\\python\\project");
    fireEvent.change(input, { target: { value: "C:\\missing_dir" } });
    fireEvent.click(screen.getByRole("button", { name: /Import Project/i }));
    await waitFor(() => {
      expect(screen.getByText("Local directory does not exist")).toBeInTheDocument();
    });
  });
});
