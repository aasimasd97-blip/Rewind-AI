import React from "react";

export const DiffViewer: React.FC<{ diff: string; emptyLabel?: string }> = ({
  diff,
  emptyLabel = "No file modifications in this diff.",
}) => {
  if (!diff || !diff.trim()) {
    return (
      <div className="p-4 text-xs text-zinc-500 dark:text-zinc-400 border border-zinc-200 dark:border-zinc-800 rounded-md bg-zinc-50 dark:bg-zinc-900/60">
        {emptyLabel}
      </div>
    );
  }

  const lines = diff.split("\n");
  return (
    <div className="border border-zinc-200 dark:border-zinc-800 rounded-md overflow-hidden bg-white dark:bg-zinc-950 font-mono text-xs">
      <div className="overflow-x-auto max-h-[420px] overflow-y-auto">
        {lines.map((line, idx) => {
          let cls = "text-zinc-700 dark:text-zinc-300";
          if (line.startsWith("+++") || line.startsWith("---")) {
            cls = "bg-zinc-100 dark:bg-zinc-900 text-zinc-700 dark:text-zinc-300 font-semibold";
          } else if (line.startsWith("@@")) {
            cls = "bg-sky-500/10 text-sky-700 dark:text-sky-300";
          } else if (line.startsWith("+")) {
            cls = "bg-emerald-500/10 text-emerald-800 dark:text-emerald-300";
          } else if (line.startsWith("-")) {
            cls = "bg-rose-500/10 text-rose-800 dark:text-rose-300";
          }
          return (
            <div key={idx} className={`px-3 py-0.5 whitespace-pre ${cls}`}>
              <span className="inline-block w-8 select-none text-zinc-400 dark:text-zinc-600 text-right mr-3">
                {idx + 1}
              </span>
              {line}
            </div>
          );
        })}
      </div>
    </div>
  );
};
