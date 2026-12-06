import React, { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { FileCode2, Folder, FolderOpen, GitCommit, Play } from "lucide-react";
import { DependencyGraph } from "../components/DependencyGraph";
import { api } from "../services/api";
import type {
  DependencyGraphResponse,
  FileContentResponse,
  FileNode,
  ProjectResponse,
} from "../types/api";

const TreeBranch: React.FC<{
  node: FileNode;
  selectedPath: string | null;
  onSelect: (path: string) => void;
}> = ({ node, selectedPath, onSelect }) => {
  const [open, setOpen] = useState(node.path === ".");

  if (!node.is_dir) {
    return (
      <button
        type="button"
        onClick={() => onSelect(node.path)}
        className={`w-full flex items-center gap-1.5 px-2 py-1 text-xs rounded text-left ${
          selectedPath === node.path
            ? "bg-indigo-600/15 text-indigo-600 dark:text-indigo-300 font-medium"
            : "hover:bg-zinc-100 dark:hover:bg-zinc-800 text-zinc-700 dark:text-zinc-300"
        }`}
      >
        <FileCode2 className="w-3.5 h-3.5 shrink-0 text-zinc-400" />
        <span className="truncate">{node.name}</span>
      </button>
    );
  }

  return (
    <div>
      {node.path !== "." && (
        <button
          type="button"
          onClick={() => setOpen((o) => !o)}
          className="w-full flex items-center gap-1.5 px-2 py-1 text-xs rounded hover:bg-zinc-100 dark:hover:bg-zinc-800 text-left font-medium"
        >
          {open ? (
            <FolderOpen className="w-3.5 h-3.5 text-amber-500 shrink-0" />
          ) : (
            <Folder className="w-3.5 h-3.5 text-amber-500 shrink-0" />
          )}
          <span className="truncate">{node.name}</span>
        </button>
      )}
      {open && (
        <div className={node.path === "." ? "" : "pl-3 border-l border-zinc-200 dark:border-zinc-800 ml-2"}>
          {node.children.map((child) => (
            <TreeBranch
              key={child.path}
              node={child}
              selectedPath={selectedPath}
              onSelect={onSelect}
            />
          ))}
        </div>
      )}
    </div>
  );
};

export const ProjectWorkspacePage: React.FC = () => {
  const [searchParams, setSearchParams] = useSearchParams();
  const navigate = useNavigate();
  const [projects, setProjects] = useState<ProjectResponse[]>([]);
  const [selectedId, setSelectedId] = useState<string>(searchParams.get("project") || "");
  const [project, setProject] = useState<ProjectResponse | null>(null);
  const [tree, setTree] = useState<FileNode | null>(null);
  const [graph, setGraph] = useState<DependencyGraphResponse | null>(null);
  const [selectedPath, setSelectedPath] = useState<string | null>(null);
  const [fileContent, setFileContent] = useState<FileContentResponse | null>(null);
  const [tab, setTab] = useState<"code" | "graph" | "git">("code");

  useEffect(() => {
    api.listProjects().then((list) => {
      setProjects(list);
      if (!selectedId && list.length > 0) {
        setSelectedId(list[0].id);
      }
    });
  }, []);

  useEffect(() => {
    if (!selectedId) return;
    setSearchParams({ project: selectedId });
    Promise.all([
      api.getProject(selectedId),
      api.getProjectTree(selectedId),
      api.getProjectGraph(selectedId),
    ]).then(([proj, t, g]) => {
      setProject(proj);
      setTree(t);
      setGraph(g);
      if (proj.entry_point) {
        setSelectedPath(proj.entry_point);
        api.getProjectFile(selectedId, proj.entry_point).then(setFileContent).catch(() => {});
      }
    });
  }, [selectedId]);

  const handleSelectFile = async (path: string) => {
    if (!selectedId) return;
    setSelectedPath(path);
    setTab("code");
    const content = await api.getProjectFile(selectedId, path);
    setFileContent(content);
  };

  if (projects.length === 0) {
    return (
      <div className="p-8 text-center text-sm text-zinc-500">
        No projects imported yet. Import a project from the Dashboard first.
      </div>
    );
  }

  return (
    <div className="space-y-4 max-w-7xl mx-auto">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-3">
          <h1 className="text-xl font-semibold">Project Workspace</h1>
          <select
            value={selectedId}
            onChange={(e) => setSelectedId(e.target.value)}
            className="px-3 py-1.5 text-sm rounded border border-zinc-300 dark:border-zinc-700 bg-white dark:bg-zinc-900"
          >
            {projects.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name} ({p.framework})
              </option>
            ))}
          </select>
        </div>

        {project && (
          <button
            type="button"
            onClick={() => navigate(`/investigations/new?project=${project.id}`)}
            className="inline-flex items-center gap-2 px-3.5 py-2 rounded-md bg-indigo-600 hover:bg-indigo-500 text-white text-sm font-medium"
          >
            <Play className="w-4 h-4" /> Investigate Failure
          </button>
        )}
      </div>

      {project && (
        <div className="grid grid-cols-2 md:grid-cols-5 gap-3 text-xs">
          <div className="p-3 rounded border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900">
            <div className="text-zinc-500">Framework</div>
            <div className="font-medium mt-0.5">{project.framework}</div>
          </div>
          <div className="p-3 rounded border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900">
            <div className="text-zinc-500">Entry Point</div>
            <div className="font-mono mt-0.5 truncate">{project.entry_point || "None"}</div>
          </div>
          <div className="p-3 rounded border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900">
            <div className="text-zinc-500">Dependencies</div>
            <div className="font-medium mt-0.5">
              {project.intelligence.dependency_inventory.length} declared
            </div>
          </div>
          <div className="p-3 rounded border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900">
            <div className="text-zinc-500">Tests</div>
            <div className="font-medium mt-0.5">
              {project.intelligence.test_inventory.length} file(s)
            </div>
          </div>
          <div className="p-3 rounded border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900">
            <div className="text-zinc-500">Git Status</div>
            <div className="font-medium mt-0.5">
              {project.intelligence.git_available
                ? `${project.intelligence.git_branch} (${
                    project.intelligence.git_dirty ? "dirty" : "clean"
                  })`
                : "No Git repo"}
            </div>
          </div>
        </div>
      )}

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-4">
        {/* File Tree & Metadata */}
        <div className="lg:col-span-4 space-y-4">
          <div className="p-3 rounded-lg border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 max-h-[420px] overflow-y-auto">
            <div className="text-xs font-semibold uppercase tracking-wider text-zinc-500 mb-2">
              Project Files
            </div>
            {tree && (
              <TreeBranch
                node={tree}
                selectedPath={selectedPath}
                onSelect={handleSelectFile}
              />
            )}
          </div>

          {project && (
            <div className="p-3 rounded-lg border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 space-y-2 text-xs">
              <div className="font-semibold uppercase tracking-wider text-zinc-500">
                Health Observations
              </div>
              {project.intelligence.health_observations.length === 0 ? (
                <div className="text-emerald-500">No static health issues flagged.</div>
              ) : (
                <ul className="list-disc pl-4 space-y-1 text-amber-600 dark:text-amber-300">
                  {project.intelligence.health_observations.map((obs, idx) => (
                    <li key={idx}>{obs}</li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>

        {/* Code / Dependency Graph / Git */}
        <div className="lg:col-span-8 rounded-lg border border-zinc-200 dark:border-zinc-800 bg-white dark:bg-zinc-900 overflow-hidden">
          <div className="px-4 py-2 border-b border-zinc-200 dark:border-zinc-800 flex items-center justify-between">
            <div className="flex gap-2 text-xs">
              {(["code", "graph", "git"] as const).map((t) => (
                <button
                  key={t}
                  type="button"
                  onClick={() => setTab(t)}
                  className={`px-3 py-1.5 rounded capitalize ${
                    tab === t
                      ? "bg-indigo-600/15 text-indigo-600 dark:text-indigo-300 font-medium"
                      : "text-zinc-500 hover:text-zinc-200"
                  }`}
                >
                  {t === "code"
                    ? "Source Viewer"
                    : t === "graph"
                    ? "Dependency Graph"
                    : "Git History & Deps"}
                </button>
              ))}
            </div>
            {fileContent && tab === "code" && (
              <span className="text-[11px] font-mono text-zinc-500">
                {fileContent.relative_path} ({fileContent.size_bytes} B)
                {fileContent.redacted && " • [Secrets Redacted]"}
              </span>
            )}
          </div>

          <div className="p-4">
            {tab === "code" && (
              <pre className="text-xs font-mono overflow-x-auto max-h-[500px] overflow-y-auto p-3 rounded bg-zinc-50 dark:bg-zinc-950 border border-zinc-200 dark:border-zinc-800">
                {fileContent ? fileContent.content : "Select a file from the left tree to inspect."}
              </pre>
            )}

            {tab === "graph" && <DependencyGraph graph={graph} />}

            {tab === "git" && project && (
              <div className="space-y-4 text-xs">
                <div>
                  <h3 className="font-semibold mb-2">Declared Dependencies</h3>
                  {project.intelligence.dependency_inventory.length === 0 ? (
                    <div className="text-zinc-500">None declared.</div>
                  ) : (
                    <div className="flex flex-wrap gap-2">
                      {project.intelligence.dependency_inventory.map((d, idx) => (
                        <span
                          key={idx}
                          className="px-2 py-1 rounded border border-zinc-300 dark:border-zinc-700 font-mono"
                        >
                          {d.name}
                          {d.specifier} ({d.source})
                        </span>
                      ))}
                    </div>
                  )}
                </div>

                <div>
                  <h3 className="font-semibold mb-2">Recent Commits</h3>
                  {project.intelligence.recent_commits.length === 0 ? (
                    <div className="text-zinc-500">No Git commits available.</div>
                  ) : (
                    <div className="space-y-2">
                      {project.intelligence.recent_commits.map((c) => (
                        <div
                          key={c.sha}
                          className="p-2.5 rounded border border-zinc-200 dark:border-zinc-800 flex items-start gap-2"
                        >
                          <GitCommit className="w-4 h-4 text-indigo-400 shrink-0 mt-0.5" />
                          <div>
                            <div className="font-medium">
                              <span className="font-mono text-indigo-400 mr-2">
                                {c.short_sha}
                              </span>
                              {c.message}
                            </div>
                            <div className="text-zinc-500 mt-0.5">
                              {c.author} • {c.files_changed.join(", ")}
                            </div>
                          </div>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
};
