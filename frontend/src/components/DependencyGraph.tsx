import React, { useMemo } from "react";
import {
  Background,
  Controls,
  MarkerType,
  ReactFlow,
  type Edge,
  type Node,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import type { DependencyGraphResponse } from "../types/api";

export const DependencyGraph: React.FC<{ graph: DependencyGraphResponse | null }> = ({
  graph,
}) => {
  const { nodes, edges } = useMemo(() => {
    if (!graph || graph.nodes.length === 0) {
      return { nodes: [] as Node[], edges: [] as Edge[] };
    }

    const colorMap: Record<string, { bg: string; border: string; text: string }> = {
      entry: { bg: "#0f766e", border: "#14b8a6", text: "#f0fdfa" },
      module: { bg: "#1e293b", border: "#475569", text: "#f1f5f9" },
      test: { bg: "#312e81", border: "#6366f1", text: "#eef2ff" },
      external: { bg: "#3f2e18", border: "#d97706", text: "#fef3c7" },
    };

    const cols = Math.max(2, Math.ceil(Math.sqrt(graph.nodes.length)));
    const rfNodes: Node[] = graph.nodes.map((n, i) => {
      const col = i % cols;
      const row = Math.floor(i / cols);
      const palette = colorMap[n.node_type] || colorMap.module;
      return {
        id: n.id,
        position: { x: col * 220 + 20, y: row * 105 + 20 },
        data: { label: `${n.label} (${n.node_type})` },
        style: {
          background: palette.bg,
          color: palette.text,
          border: `1px solid ${palette.border}`,
          borderRadius: 6,
          padding: "8px 12px",
          fontSize: 12,
          fontFamily: "JetBrains Mono, monospace",
        },
      };
    });

    const rfEdges: Edge[] = graph.edges.map((e) => ({
      id: e.id,
      source: e.source,
      target: e.target,
      label: e.relation,
      animated: e.relation === "imports",
      markerEnd: { type: MarkerType.ArrowClosed },
      style: { stroke: "#64748b" },
      labelStyle: { fontSize: 10, fill: "#94a3b8" },
    }));

    return { nodes: rfNodes, edges: rfEdges };
  }, [graph]);

  if (!graph || nodes.length === 0) {
    return (
      <div className="h-72 flex items-center justify-center text-sm text-zinc-500 border border-zinc-200 dark:border-zinc-800 rounded-md">
        No module dependency graph data available for this project.
      </div>
    );
  }

  return (
    <div className="h-[420px] w-full border border-zinc-200 dark:border-zinc-800 rounded-md overflow-hidden bg-zinc-950">
      <ReactFlow nodes={nodes} edges={edges} fitView>
        <Background gap={18} size={1} color="#27272a" />
        <Controls />
      </ReactFlow>
    </div>
  );
};
