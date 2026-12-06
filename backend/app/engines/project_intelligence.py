"""Project Intelligence Engine: safe project import, AST analysis, deps, Git, and dependency graph."""

from __future__ import annotations

import ast
import re
import shutil
import subprocess
import tomllib
import uuid
from pathlib import Path
from typing import Any

import networkx as nx
from git import InvalidGitRepositoryError, Repo
from packaging.requirements import InvalidRequirement, Requirement

from app.config import get_settings, load_execution_policy
from app.schemas.project import (
    DependencyGraphResponse,
    DependencyItem,
    FileContentResponse,
    FileNode,
    GitCommitSummary,
    GraphEdge,
    GraphNode,
    ProjectIntelligenceReport,
)
from app.security.path_guard import (
    SecurityViolationError,
    is_excluded_path,
    safe_extract_zip,
    safe_resolve_within,
    validate_git_url,
)
from app.security.redaction import is_secret_file, redact_secrets
from app.utils.hashing import compute_project_snapshot_hashes, sha256_file


_STDLIB_MODULES: set[str] = getattr(
    __import__("sys"), "stdlib_module_names", set()
)


class ProjectIntelligenceEngine:
    """Imports projects safely and performs deterministic static + Git intelligence analysis."""

    def __init__(self) -> None:
        self.settings = get_settings()
        self.policy = load_execution_policy()
        self.max_file_size = int(self.policy.get("max_file_size_bytes", 2_097_152))

    def import_local_directory(
        self, directory_path: str, name: str | None = None
    ) -> tuple[str, str, Path, Path, str]:
        """Import a local directory by creating an isolated investigation snapshot copy.

        Returns (project_id, project_name, source_path, workspace_path, snapshot_hash).
        """
        src = Path(directory_path).expanduser().resolve()
        if not src.exists() or not src.is_dir():
            raise FileNotFoundError(f"Local directory does not exist: {directory_path}")

        project_id = str(uuid.uuid4())
        project_name = name.strip() if name else src.name
        workspace_path = (self.settings.projects_dir / project_id / "snapshot").resolve()
        workspace_path.mkdir(parents=True, exist_ok=True)

        self._copy_project_safely(src, workspace_path)
        snapshot_hash, _ = compute_project_snapshot_hashes(workspace_path)
        return project_id, project_name, src, workspace_path, snapshot_hash

    def import_zip_archive(
        self, zip_file_path: Path, original_filename: str, name: str | None = None
    ) -> tuple[str, str, Path, Path, str]:
        """Import a ZIP archive using safe extraction checks."""
        project_id = str(uuid.uuid4())
        workspace_path = (self.settings.projects_dir / project_id / "snapshot").resolve()
        safe_extract_zip(zip_file_path, workspace_path)

        # If archive had a single top-level directory, unwrap it for convenience
        entries = [p for p in workspace_path.iterdir() if p.name != "__MACOSX"]
        if len(entries) == 1 and entries[0].is_dir():
            inner = entries[0]
            temp_move = workspace_path.parent / "snapshot_unwrap"
            shutil.move(str(inner), str(temp_move))
            shutil.rmtree(workspace_path, ignore_errors=True)
            shutil.move(str(temp_move), str(workspace_path))

        # Remove any secret files or excluded dirs that may have been inside the ZIP
        self._sanitize_workspace(workspace_path)

        stem = Path(original_filename).stem
        project_name = name.strip() if name else stem
        snapshot_hash, _ = compute_project_snapshot_hashes(workspace_path)
        return project_id, project_name, workspace_path, workspace_path, snapshot_hash

    def import_git_repository(
        self,
        repo_url: str,
        authorized: bool,
        branch: str | None = None,
        name: str | None = None,
    ) -> tuple[str, str, str, Path, str]:
        """Clone an external Git repository only after explicit user authorization."""
        if not authorized:
            raise SecurityViolationError(
                "Explicit user authorization is required before cloning a Git repository."
            )
        clean_url = validate_git_url(repo_url)
        project_id = str(uuid.uuid4())
        workspace_path = (self.settings.projects_dir / project_id / "snapshot").resolve()
        workspace_path.parent.mkdir(parents=True, exist_ok=True)

        cmd = ["git", "clone", "--depth", "30"]
        if branch:
            clean_branch = branch.strip()
            if clean_branch.startswith("-") or any(c.isspace() for c in clean_branch):
                raise SecurityViolationError("Invalid Git branch name")
            cmd.extend(["--branch", clean_branch])
        cmd.extend([clean_url, str(workspace_path)])

        proc = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=90,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(
                f"Git clone failed (exit {proc.returncode}): {redact_secrets(proc.stderr)}"
            )

        self._sanitize_workspace(workspace_path)
        inferred_name = clean_url.rstrip("/").split("/")[-1].removesuffix(".git")
        project_name = name.strip() if name else inferred_name
        snapshot_hash, _ = compute_project_snapshot_hashes(workspace_path)
        return project_id, project_name, clean_url, workspace_path, snapshot_hash

    def _copy_project_safely(self, src: Path, dst: Path) -> None:
        """Copy project files from src to dst, skipping excluded dirs, symlinks, large binaries, and secrets."""
        src_resolved = src.resolve()
        for item in src_resolved.rglob("*"):
            if item.is_symlink():
                continue
            rel = item.relative_to(src_resolved)
            if is_excluded_path(rel):
                # Preserve .git only as metadata copy if small? No, skip .git in snapshot copy
                # and inspect Git directly on source_path read-only!
                continue
            if item.is_dir():
                continue
            if is_secret_file(item):
                continue
            try:
                if item.stat().st_size > self.max_file_size:
                    continue
            except OSError:
                continue

            target = dst / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, target)

    def _sanitize_workspace(self, workspace: Path) -> None:
        """Remove secret files and excluded directories (except .git) from imported workspace."""
        for item in list(workspace.rglob("*")):
            if not item.exists():
                continue
            if item.is_symlink():
                item.unlink(missing_ok=True)
                continue
            rel = item.relative_to(workspace)
            if ".git" in rel.parts:
                continue
            if is_excluded_path(rel):
                if item.is_dir():
                    shutil.rmtree(item, ignore_errors=True)
                else:
                    item.unlink(missing_ok=True)
                continue
            if item.is_file() and is_secret_file(item):
                item.unlink(missing_ok=True)

    def analyze_project(
        self,
        project_id: str,
        project_name: str,
        workspace_path: Path,
        source_path: Path | None = None,
    ) -> ProjectIntelligenceReport:
        """Perform comprehensive static, dependency, AST, and Git analysis."""
        root = workspace_path.resolve()
        git_root = source_path.resolve() if source_path and source_path.exists() else root

        excluded_count = 0
        excluded_secrets_count = 0
        all_files: list[Path] = []
        python_files: list[Path] = []
        config_files: list[str] = []
        env_templates: list[str] = []
        test_files: list[str] = []

        # Count excluded items on source_path if local
        scan_base = git_root if git_root.exists() else root
        for item in scan_base.rglob("*"):
            try:
                rel = item.relative_to(scan_base)
            except ValueError:
                continue
            if is_excluded_path(rel):
                excluded_count += 1
                continue
            if item.is_file() and is_secret_file(item):
                excluded_secrets_count += 1

        for item in sorted(root.rglob("*")):
            if not item.is_file() or item.is_symlink():
                continue
            rel = item.relative_to(root)
            if is_excluded_path(rel) or is_secret_file(item):
                continue
            rel_posix = rel.as_posix()
            all_files.append(item)

            if item.suffix == ".py":
                python_files.append(item)
                name_low = item.name.lower()
                if (
                    name_low.startswith("test_")
                    or name_low.endswith("_test.py")
                    or "tests" in rel.parts
                    or "test" in rel.parts
                ):
                    test_files.append(rel_posix)
            elif item.name in {".env.example", ".env.template", ".env.sample"}:
                env_templates.append(rel_posix)
            elif item.suffix.lower() in {".toml", ".json", ".yaml", ".yml", ".ini", ".cfg"}:
                config_files.append(rel_posix)

        dependencies = self._parse_dependencies(root)
        module_map, graph, syntax_errors, circular_imports = self._analyze_python_ast(
            root, python_files
        )
        framework = self._detect_framework(dependencies, python_files)
        entry_point = self._detect_entry_point(root, python_files)
        suggested_commands = self._suggest_commands(
            entry_point, framework, test_files
        )
        git_info = self._inspect_git(git_root)

        health_observations: list[str] = []
        if syntax_errors:
            health_observations.append(
                f"Detected {len(syntax_errors)} Python syntax error(s)."
            )
        if circular_imports:
            health_observations.append(
                f"Detected {len(circular_imports)} circular import cycle(s)."
            )
        if not dependencies:
            health_observations.append(
                "No requirements.txt or pyproject.toml dependencies detected."
            )
        if not test_files:
            health_observations.append("No pytest/unittest test files detected.")
        if entry_point is None:
            health_observations.append("Could not automatically detect an entry point.")
        if excluded_secrets_count > 0:
            health_observations.append(
                f"Excluded {excluded_secrets_count} secret file(s) from analysis and AI context."
            )

        dep_graph = self._build_graph_response(
            project_id, graph, module_map, entry_point, test_files
        )

        return ProjectIntelligenceReport(
            project_name=project_name,
            project_type="python_web_service"
            if framework in {"FastAPI", "Flask", "Django"}
            else "python_application",
            detected_framework=framework,
            programming_language="Python",
            entry_point=entry_point,
            suggested_commands=suggested_commands,
            dependency_inventory=dependencies,
            test_inventory=sorted(test_files),
            config_files=sorted(config_files),
            env_templates=sorted(env_templates),
            excluded_items_count=excluded_count,
            excluded_secrets_count=excluded_secrets_count,
            health_observations=health_observations,
            git_available=git_info["available"],
            git_branch=git_info["branch"],
            git_dirty=git_info["dirty"],
            git_status_files=git_info["status_files"],
            recent_commits=git_info["recent_commits"],
            file_count=len(all_files),
            python_file_count=len(python_files),
            syntax_errors=syntax_errors,
            circular_imports=circular_imports,
            internal_dependency_graph=dep_graph,
        )

    def _parse_dependencies(self, root: Path) -> list[DependencyItem]:
        deps: list[DependencyItem] = []

        # requirements*.txt
        for req_file in sorted(root.glob("requirements*.txt")):
            rel_name = req_file.relative_to(root).as_posix()
            for raw_line in req_file.read_text(encoding="utf-8", errors="replace").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#") or line.startswith("-"):
                    continue
                try:
                    req = Requirement(line)
                    spec = str(req.specifier)
                    deps.append(
                        DependencyItem(
                            name=req.name,
                            specifier=spec,
                            source=rel_name,
                            pinned="==" in spec,
                        )
                    )
                except InvalidRequirement:
                    name_guess = re.split(r"[<>=!~\s]", line, maxsplit=1)[0]
                    deps.append(
                        DependencyItem(
                            name=name_guess,
                            specifier=line[len(name_guess) :].strip(),
                            source=rel_name,
                            pinned=False,
                        )
                    )

        # pyproject.toml
        pyproject = root / "pyproject.toml"
        if pyproject.exists():
            try:
                data = tomllib.loads(pyproject.read_text(encoding="utf-8", errors="replace"))
                project_deps = data.get("project", {}).get("dependencies", [])
                for raw in project_deps:
                    try:
                        req = Requirement(raw)
                        spec = str(req.specifier)
                        deps.append(
                            DependencyItem(
                                name=req.name,
                                specifier=spec,
                                source="pyproject.toml",
                                pinned="==" in spec,
                            )
                        )
                    except InvalidRequirement:
                        deps.append(
                            DependencyItem(
                                name=raw, specifier="", source="pyproject.toml"
                            )
                        )
            except Exception:
                pass

        return deps

    def _analyze_python_ast(
        self, root: Path, python_files: list[Path]
    ) -> tuple[dict[str, str], nx.DiGraph, list[dict[str, Any]], list[list[str]]]:
        """Parse Python ASTs for imports, syntax errors, and circular dependencies."""
        module_to_file: dict[str, str] = {}
        file_to_module: dict[str, str] = {}

        for py_file in python_files:
            rel = py_file.relative_to(root).as_posix()
            parts = list(py_file.relative_to(root).with_suffix("").parts)
            if parts and parts[-1] == "__init__":
                parts = parts[:-1]
            mod_name = ".".join(parts) if parts else py_file.stem
            module_to_file[mod_name] = rel
            file_to_module[rel] = mod_name

        graph = nx.DiGraph()
        for mod, rel in module_to_file.items():
            graph.add_node(mod, node_type="module", file_path=rel)

        syntax_errors: list[dict[str, Any]] = []

        for py_file in python_files:
            rel = py_file.relative_to(root).as_posix()
            src_mod = file_to_module[rel]
            text = py_file.read_text(encoding="utf-8", errors="replace")
            try:
                tree = ast.parse(text, filename=rel)
            except SyntaxError as exc:
                syntax_errors.append(
                    {
                        "file": rel,
                        "line": exc.lineno,
                        "offset": exc.offset,
                        "message": exc.msg,
                    }
                )
                continue

            for node in ast.walk(tree):
                imported_targets: list[str] = []
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        imported_targets.append(alias.name)
                elif isinstance(node, ast.ImportFrom):
                    if node.level and node.level > 0:
                        pkg_parts = src_mod.split(".")
                        base_parts = (
                            pkg_parts[: -node.level]
                            if len(pkg_parts) >= node.level
                            else []
                        )
                        target = (
                            ".".join(base_parts + ([node.module] if node.module else []))
                        )
                        if target:
                            imported_targets.append(target)
                    elif node.module:
                        imported_targets.append(node.module)

                for target in imported_targets:
                    top = target.split(".")[0]
                    # Check if internal module
                    matched_internal = None
                    if target in module_to_file:
                        matched_internal = target
                    elif top in module_to_file:
                        matched_internal = top
                    else:
                        # Handle src.pkg style or prefix match
                        for candidate_mod in module_to_file:
                            if candidate_mod == target or candidate_mod.endswith(
                                f".{target}"
                            ):
                                matched_internal = candidate_mod
                                break

                    if matched_internal and matched_internal != src_mod:
                        graph.add_edge(src_mod, matched_internal, relation="imports")
                    elif top and top not in _STDLIB_MODULES and top not in module_to_file:
                        ext_id = f"ext:{top}"
                        if not graph.has_node(ext_id):
                            graph.add_node(ext_id, node_type="external", file_path=None)
                        graph.add_edge(src_mod, ext_id, relation="depends_on")

        # Detect cycles on internal modules only
        internal_subgraph = graph.subgraph(list(module_to_file.keys()))
        cycles: list[list[str]] = []
        try:
            for idx, cycle in enumerate(nx.simple_cycles(internal_subgraph)):
                if idx >= 10:
                    break
                cycles.append(cycle)
        except Exception:
            pass

        return module_to_file, graph, syntax_errors, cycles

    def _detect_framework(
        self, dependencies: list[DependencyItem], python_files: list[Path]
    ) -> str:
        dep_names = {d.name.lower().replace("_", "-") for d in dependencies}
        if "fastapi" in dep_names:
            return "FastAPI"
        if "django" in dep_names:
            return "Django"
        if "flask" in dep_names:
            return "Flask"
        if "pytest" in dep_names:
            return "Python / Pytest"

        # Fallback to scanning imports in first 30 python files
        for py_file in python_files[:30]:
            text = py_file.read_text(encoding="utf-8", errors="replace")
            if "from fastapi import" in text or "import fastapi" in text:
                return "FastAPI"
            if "from flask import" in text or "import flask" in text:
                return "Flask"
            if "django" in text:
                return "Django"
        return "Python Standard"

    def _detect_entry_point(
        self, root: Path, python_files: list[Path]
    ) -> str | None:
        candidates = [
            "main.py",
            "app.py",
            "run.py",
            "server.py",
            "manage.py",
            "app/main.py",
            "src/main.py",
            "src/app.py",
        ]
        for rel in candidates:
            if (root / rel).is_file():
                return rel

        # Check __main__ block
        for py_file in python_files:
            rel = py_file.relative_to(root).as_posix()
            if rel.startswith("tests/") or py_file.name.startswith("test_"):
                continue
            text = py_file.read_text(encoding="utf-8", errors="replace")
            if 'if __name__ == "__main__"' in text or "if __name__ == '__main__'" in text:
                return rel
        return None

    def _suggest_commands(
        self, entry_point: str | None, framework: str, test_files: list[str]
    ) -> list[str]:
        cmds: list[str] = []
        if entry_point:
            if framework == "FastAPI":
                mod = entry_point.removesuffix(".py").replace("/", ".")
                cmds.append(f"uvicorn {mod}:app --host 127.0.0.1 --port 8000")
            cmds.append(f"python {entry_point}")
        if test_files:
            cmds.append("python -m pytest")
        cmds.append("python -m compileall -q .")
        return cmds

    def _inspect_git(self, repo_root: Path) -> dict[str, Any]:
        info: dict[str, Any] = {
            "available": False,
            "branch": None,
            "dirty": False,
            "status_files": [],
            "recent_commits": [],
        }
        try:
            repo = Repo(repo_root, search_parent_directories=False)
        except (InvalidGitRepositoryError, Exception):
            return info

        info["available"] = True
        try:
            info["branch"] = (
                repo.active_branch.name if not repo.head.is_detached else "DETACHED_HEAD"
            )
        except Exception:
            info["branch"] = "unknown"

        try:
            info["dirty"] = repo.is_dirty(untracked_files=True)
            changed = [item.a_path for item in repo.index.diff(None)]
            untracked = list(repo.untracked_files)
            info["status_files"] = sorted(set(changed + untracked))[:50]
        except Exception:
            pass

        try:
            commits: list[GitCommitSummary] = []
            for c in repo.iter_commits(max_count=15):
                files_changed = list(c.stats.files.keys())[:25]
                commits.append(
                    GitCommitSummary(
                        sha=c.hexsha,
                        short_sha=c.hexsha[:8],
                        author=str(c.author.name or "unknown"),
                        message=c.message.strip().splitlines()[0]
                        if c.message
                        else "",
                        committed_at=c.committed_datetime.isoformat(),
                        files_changed=files_changed,
                    )
                )
            info["recent_commits"] = commits
        except Exception:
            pass

        return info

    def _build_graph_response(
        self,
        project_id: str,
        graph: nx.DiGraph,
        module_map: dict[str, str],
        entry_point: str | None,
        test_files: list[str],
    ) -> DependencyGraphResponse:
        test_set = set(test_files)
        nodes: list[GraphNode] = []
        for node_id, attrs in graph.nodes(data=True):
            ntype = attrs.get("node_type", "module")
            fpath = attrs.get("file_path")
            if fpath and entry_point and fpath == entry_point:
                ntype = "entry"
            elif fpath and fpath in test_set:
                ntype = "test"
            label = node_id.removeprefix("ext:")
            nodes.append(
                GraphNode(
                    id=node_id,
                    label=label,
                    node_type=ntype,
                    file_path=fpath,
                )
            )

        edges: list[GraphEdge] = []
        for idx, (u, v, attrs) in enumerate(graph.edges(data=True)):
            edges.append(
                GraphEdge(
                    id=f"e-{idx}",
                    source=u,
                    target=v,
                    relation=attrs.get("relation", "imports"),
                )
            )

        cycles: list[list[str]] = []
        internal = graph.subgraph(list(module_map.keys()))
        try:
            for idx, cyc in enumerate(nx.simple_cycles(internal)):
                if idx >= 10:
                    break
                cycles.append(cyc)
        except Exception:
            pass

        return DependencyGraphResponse(
            project_id=project_id,
            nodes=nodes,
            edges=edges,
            circular_dependencies=cycles,
        )

    def build_file_tree(self, workspace_path: Path) -> FileNode:
        """Build recursive file tree excluding excluded/secret files."""
        root = workspace_path.resolve()

        def _walk(current: Path) -> FileNode:
            rel = current.relative_to(root)
            if current.is_file():
                return FileNode(
                    path=rel.as_posix(),
                    name=current.name,
                    is_dir=False,
                    size_bytes=current.stat().st_size,
                    sha256=sha256_file(current),
                )
            children: list[FileNode] = []
            for entry in sorted(
                current.iterdir(), key=lambda p: (not p.is_dir(), p.name.lower())
            ):
                if entry.is_symlink():
                    continue
                entry_rel = entry.relative_to(root)
                if is_excluded_path(entry_rel):
                    continue
                if entry.is_file() and is_secret_file(entry):
                    continue
                children.append(_walk(entry))
            return FileNode(
                path=rel.as_posix() if rel != Path(".") else ".",
                name=current.name,
                is_dir=True,
                children=children,
            )

        return _walk(root)

    def read_project_file(
        self, project_id: str, workspace_path: Path, relative_path: str
    ) -> FileContentResponse:
        """Safely read a project file inside workspace_path with secret redaction."""
        target = safe_resolve_within(workspace_path, relative_path)
        if not target.exists() or not target.is_file():
            raise FileNotFoundError(f"File not found: {relative_path}")
        if is_secret_file(target):
            raise SecurityViolationError(
                f"Access to secret file '{relative_path}' is denied."
            )
        raw_text = target.read_text(encoding="utf-8", errors="replace")
        redacted_text = (
            redact_secrets(raw_text) if self.settings.rewind_redact_secrets else raw_text
        )
        return FileContentResponse(
            project_id=project_id,
            relative_path=Path(relative_path).as_posix(),
            content=redacted_text,
            redacted=(redacted_text != raw_text),
            sha256=sha256_file(target),
            size_bytes=target.stat().st_size,
        )
