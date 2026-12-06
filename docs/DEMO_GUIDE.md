# Demonstration Guide

All 10 intentionally broken Python demonstration projects live in `fixtures/demo_projects/`:

1. `01_missing_dependency` — Imports `yaml` (`PyYAML`), missing from `requirements.txt`.
2. `02_incorrect_import` — `main.py` imports `compute_totl` instead of `compute_total` from `pricing.py`.
3. `03_syntax_error` — Missing `:` in `calculator.py`.
4. `04_broken_config` — `service.py` accesses `os.environ["APP_ENV"]` without default or `.env.example` entry.
5. `05_invalid_file_path` — `loader.py` opens `"data/confg.json"` instead of `"data/config.json"`.
6. `06_circular_import` — Mutual top-level imports between `module_a.py` and `module_b.py`.
7. `07_incorrect_entry_point` — Invoking `python app.py` when the app lives at `src/server.py`.
8. `08_dependency_conflict` — Conflicting `pydantic==1.10.0` and `pydantic==2.9.0` pins in `requirements.txt`.
9. `09_git_regression` — Real Git repository initialized by `fixtures/init_git_fixture.py` where commit 2 introduced `cents // 100`.
10. `10_secondary_regression` — `billing.py` where naive changes must pass both `test_apply_tax` and `test_calculate_invoice`.

## Running a Demo via UI

1. Start Rewind AI (`.\scripts\start.ps1`) and open `http://127.0.0.1:5173`.
2. On the **Dashboard**, import `C:\...\Rewind-AI\fixtures\demo_projects\02_incorrect_import` (local directory).
3. Inspect the AST dependency graph and files in **Project Workspace**.
4. Click **Investigate Failure**, enter `python main.py`, and start investigation.
5. Watch live stages in **Live Investigation**, inspect ranked candidates & diffs in **Recovery Laboratory**, and approve/apply or roll back in **Recovery Approval** and **Recovery History**.
