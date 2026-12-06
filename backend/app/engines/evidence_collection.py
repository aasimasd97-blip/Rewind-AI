"""Evidence Collection Engine: deterministic failure recognition and traceable evidence IDs."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from pathlib import Path

from packaging.specifiers import InvalidSpecifier, SpecifierSet

from app.schemas.investigation import EvidenceItem, ReproductionResult
from app.schemas.project import ProjectIntelligenceReport
from app.security.path_guard import is_excluded_path
from app.security.redaction import is_secret_file, redact_secrets


_STDLIB_MODULES: set[str] = getattr(
    __import__("sys"), "stdlib_module_names", set()
)

_FRAME_RE = re.compile(r'File "([^"]+)", line (\d+)(?:, in ([^\n]+))?')
_ERROR_LINE_RE = re.compile(
    r"^([A-Za-z_][A-Za-z0-9_.]*(?:Error|Exception)):\s*(.+)$", re.MULTILINE
)
_ENV_KEY_RE = re.compile(
    r"""os\.(?:environ(?:\.get)?|getenv)[\[(]\s*["']([A-Z0-9_]+)["']"""
)


class EvidenceCollectionEngine:
    """Deterministically extracts structured, cited evidence items from failure artifacts."""

    def collect(
        self,
        workspace_path: Path,
        intelligence: ProjectIntelligenceReport,
        reproduction: ReproductionResult | None,
        user_traceback: str | None = None,
        log_excerpt: str | None = None,
        failing_command: str | None = None,
    ) -> list[EvidenceItem]:
        items: list[EvidenceItem] = []
        counter = 0

        def add_item(
            source: str,
            observation: str,
            category: str,
            error_type: str | None = None,
            line_number: int | None = None,
            raw_snippet: str | None = None,
        ) -> None:
            nonlocal counter
            counter += 1
            items.append(
                EvidenceItem(
                    evidence_id=f"EV-{counter:03d}",
                    source=source,
                    line_number=line_number,
                    observation=redact_secrets(observation),
                    category=category,
                    error_type=error_type,
                    timestamp=datetime.now(timezone.utc).isoformat(),
                    raw_snippet=redact_secrets(raw_snippet)[:600]
                    if raw_snippet
                    else None,
                )
            )

        # 1. Analyze combined tracebacks & logs
        combined_logs = "\n".join(
            part
            for part in [
                reproduction.stderr if reproduction else "",
                reproduction.stdout if reproduction else "",
                reproduction.traceback if reproduction and reproduction.traceback else "",
                user_traceback or "",
                log_excerpt or "",
            ]
            if part
        )

        if combined_logs.strip():
            self._extract_from_traceback_and_logs(combined_logs, workspace_path, add_item)

        # 2. Static syntax errors from Project Intelligence
        for syn in intelligence.syntax_errors:
            add_item(
                source=syn.get("file", "unknown"),
                line_number=syn.get("line"),
                observation=(
                    f"SyntaxError in {syn.get('file')}:{syn.get('line')}: "
                    f"{syn.get('message')}"
                ),
                category="syntax_analysis",
                error_type="SyntaxError",
            )

        # 3. Circular imports from AST graph
        for cycle in intelligence.circular_imports:
            add_item(
                source="ast_dependency_graph",
                observation=f"Circular import cycle detected: {' -> '.join(cycle)} -> {cycle[0]}",
                category="import_graph",
                error_type="CircularImport",
            )

        # 4. Dependency vs import check & version conflict checks
        self._check_dependencies_and_imports(workspace_path, intelligence, add_item)

        # 5. Configuration / environment variable checks
        self._check_configuration_requirements(workspace_path, intelligence, add_item)

        # 6. Entry point validation
        if failing_command:
            self._check_entry_point_command(workspace_path, failing_command, add_item)

        # 7. Recent Git changes touching mentioned files
        mentioned_files = {item.source for item in items if "/" in item.source or item.source.endswith(".py")}
        for commit in intelligence.recent_commits[:5]:
            overlap = [
                f for f in commit.files_changed if any(f.endswith(m) or m.endswith(f) for m in mentioned_files)
            ]
            if overlap or (intelligence.recent_commits.index(commit) == 0 and commit.files_changed):
                add_item(
                    source=f"git:{commit.short_sha}",
                    observation=(
                        f"Recent Git commit {commit.short_sha} ('{commit.message}') "
                        f"modified: {', '.join(commit.files_changed[:6])}"
                    ),
                    category="git_history",
                    error_type="RecentChange",
                )

        return items

    def _normalize_traceback_path(self, raw_file: str, workspace_path: Path) -> str:
        clean = raw_file.replace("\\", "/")
        if "/workspace/" in clean:
            return clean.split("/workspace/", 1)[1].lstrip("/")
        # Match against known project files by suffix
        root = workspace_path.resolve()
        best_match: str | None = None
        for p in root.rglob("*"):
            if not p.is_file() or p.is_symlink():
                continue
            rel = p.relative_to(root)
            if is_excluded_path(rel):
                continue
            rel_posix = rel.as_posix()
            if clean.endswith("/" + rel_posix) or clean == rel_posix:
                if best_match is None or len(rel_posix) > len(best_match):
                    best_match = rel_posix
        if best_match:
            return best_match
        return Path(clean).name or "runtime_log"

    def _extract_from_traceback_and_logs(
        self, text: str, workspace_path: Path, add_item
    ) -> None:
        frames = _FRAME_RE.findall(text)
        last_file, last_line = ("runtime_log", None)
        if frames:
            for raw_file, raw_line, _fn in reversed(frames):
                if raw_file.startswith("<"):
                    continue
                norm = self._normalize_traceback_path(raw_file, workspace_path)
                if (workspace_path / norm).exists():
                    last_file = norm
                    last_line = int(raw_line)
                    break
            else:
                raw_file, raw_line, _fn = frames[-1]
                last_file = self._normalize_traceback_path(raw_file, workspace_path)
                last_line = int(raw_line)

        recognized_types = {
            "ModuleNotFoundError": "missing_dependency_or_import",
            "ImportError": "import_error",
            "SyntaxError": "syntax_error",
            "IndentationError": "syntax_error",
            "NameError": "name_error",
            "AttributeError": "attribute_error",
            "TypeError": "type_error",
            "KeyError": "key_error",
            "FileNotFoundError": "invalid_file_path",
            "AssertionError": "failed_assertion",
        }

        seen_errors: set[tuple[str, str]] = set()
        for err_type, msg in _ERROR_LINE_RE.findall(text):
            short_type = err_type.split(".")[-1]
            key = (short_type, msg.strip()[:120])
            if key in seen_errors:
                continue
            seen_errors.add(key)

            cat = recognized_types.get(short_type, "runtime_exception")
            if short_type == "KeyError" and any(
                hint in text for hint in ("os.environ", "environ[", "getenv")
            ):
                cat = "missing_configuration"
            if short_type == "ImportError" and "partially initialized module" in msg:
                cat = "circular_import"
                short_type = "CircularImport"

            add_item(
                source=last_file,
                line_number=last_line,
                observation=f"{short_type}: {msg.strip()}",
                category=cat,
                error_type=short_type,
                raw_snippet=text[-500:],
            )

        # Detect pytest assertion failures if no explicit Error line captured
        if "FAILED " in text and not any(t[0] == "AssertionError" for t in seen_errors):
            for line in text.splitlines():
                if line.startswith("FAILED ") or line.startswith("E   assert"):
                    add_item(
                        source=last_file,
                        line_number=last_line,
                        observation=f"Test failure: {line.strip()}",
                        category="failed_assertion",
                        error_type="AssertionError",
                        raw_snippet=line.strip(),
                    )

        # Detect pip / dependency version conflict messages
        if (
            "ResolutionImpossible" in text
            or "incompatible" in text.lower()
            or "version conflict" in text.lower()
            or "DistributionNotFound" in text
        ):
            add_item(
                source="dependencies",
                observation="Dependency version conflict or incompatible requirement detected in logs.",
                category="dependency_conflict",
                error_type="DependencyConflict",
                raw_snippet=text[-500:],
            )

    def _check_dependencies_and_imports(
        self,
        workspace_path: Path,
        intelligence: ProjectIntelligenceReport,
        add_item,
    ) -> None:
        declared: dict[str, list[str]] = {}
        for dep in intelligence.dependency_inventory:
            norm = dep.name.lower().replace("_", "-")
            declared.setdefault(norm, []).append(dep.specifier)

        # Check conflicting specifiers across requirements files
        for pkg, specs in declared.items():
            non_empty = [s for s in specs if s]
            if len(non_empty) > 1:
                try:
                    combined = SpecifierSet(",".join(non_empty))
                    # Probe whether any contradictory == pins exist
                    pins = [s.removeprefix("==") for s in non_empty if s.startswith("==")]
                    if len(set(pins)) > 1 or (pins and not all(p in combined for p in pins)):
                        add_item(
                            source="requirements",
                            observation=(
                                f"Conflicting dependency constraints for '{pkg}': {', '.join(non_empty)}"
                            ),
                            category="dependency_conflict",
                            error_type="DependencyConflict",
                        )
                except InvalidSpecifier:
                    pass

        # Compare external AST imports against declared dependencies
        if intelligence.internal_dependency_graph:
            internal_mods = {
                n.id.split(".")[0]
                for n in intelligence.internal_dependency_graph.nodes
                if n.node_type != "external"
            }
            for node in intelligence.internal_dependency_graph.nodes:
                if node.node_type != "external":
                    continue
                mod = node.label
                if mod in _STDLIB_MODULES or mod in internal_mods:
                    continue
                norm = mod.lower().replace("_", "-")
                # Common import-to-PyPI aliases
                aliases = {"yaml": "pyyaml", "cv2": "opencv-python", "pil": "pillow", "dotenv": "python-dotenv", "bs4": "beautifulsoup4", "sklearn": "scikit-learn"}
                pypi_guess = aliases.get(norm, norm)
                if norm not in declared and pypi_guess not in declared:
                    add_item(
                        source="requirements.txt",
                        observation=(
                            f"External module '{mod}' is imported in project code "
                            f"but not declared in requirements.txt or pyproject.toml."
                        ),
                        category="missing_dependency",
                        error_type="ModuleNotFoundError",
                    )

    def _check_configuration_requirements(
        self,
        workspace_path: Path,
        intelligence: ProjectIntelligenceReport,
        add_item,
    ) -> None:
        required_keys: dict[str, tuple[str, int]] = {}
        root = workspace_path.resolve()
        for py_file in sorted(root.rglob("*.py")):
            if py_file.is_symlink():
                continue
            rel = py_file.relative_to(root)
            if is_excluded_path(rel) or is_secret_file(py_file):
                continue
            text = py_file.read_text(encoding="utf-8", errors="replace")
            for idx, line in enumerate(text.splitlines(), start=1):
                if "os.environ[" in line:
                    for key in _ENV_KEY_RE.findall(line):
                        required_keys.setdefault(key, (rel.as_posix(), idx))

        template_keys: set[str] = set()
        for tpl in intelligence.env_templates:
            tpl_path = root / tpl
            if tpl_path.exists():
                for line in tpl_path.read_text(encoding="utf-8", errors="replace").splitlines():
                    stripped = line.strip()
                    if stripped and not stripped.startswith("#") and "=" in stripped:
                        template_keys.add(stripped.split("=", 1)[0].strip())

        for key, (rel_file, line_no) in required_keys.items():
            if template_keys and key not in template_keys:
                add_item(
                    source=rel_file,
                    line_number=line_no,
                    observation=(
                        f"Environment variable '{key}' accessed via os.environ['{key}'] "
                        f"is missing from environment template ({', '.join(intelligence.env_templates)})."
                    ),
                    category="missing_configuration",
                    error_type="MissingConfiguration",
                )

    def _check_entry_point_command(
        self, workspace_path: Path, failing_command: str, add_item
    ) -> None:
        tokens = failing_command.strip().split()
        if not tokens:
            return
        # Check python <script.py>
        if tokens[0] in {"python", "python3"} and len(tokens) >= 2 and tokens[1].endswith(".py"):
            target = workspace_path / tokens[1]
            if not target.exists():
                add_item(
                    source=tokens[1],
                    observation=(
                        f"Configured entry point script '{tokens[1]}' in command "
                        f"'{failing_command}' does not exist in project root."
                    ),
                    category="entry_point_error",
                    error_type="IncorrectEntryPoint",
                )
        # Check uvicorn module:app
        if tokens[0] == "uvicorn" and len(tokens) >= 2 and ":" in tokens[1]:
            mod_part = tokens[1].split(":", 1)[0]
            mod_path = workspace_path / (mod_part.replace(".", "/") + ".py")
            pkg_init = workspace_path / mod_part.replace(".", "/") / "__init__.py"
            if not mod_path.exists() and not pkg_init.exists():
                add_item(
                    source=mod_part,
                    observation=(
                        f"Uvicorn ASGI target module '{tokens[1]}' does not resolve to an existing Python module."
                    ),
                    category="entry_point_error",
                    error_type="IncorrectEntryPoint",
                )
