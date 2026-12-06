import React from "react";

const STYLE_MAP: Record<string, string> = {
  Verified: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30",
  COMPLETED: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30",
  APPLIED: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30",
  SUCCESS: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30",
  "Partially verified": "bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/30",
  AWAITING_APPROVAL: "bg-sky-500/15 text-sky-700 dark:text-sky-300 border-sky-500/30",
  Failed: "bg-rose-500/15 text-rose-700 dark:text-rose-300 border-rose-500/30",
  FAILED: "bg-rose-500/15 text-rose-700 dark:text-rose-300 border-rose-500/30",
  POST_VERIFICATION_FAILED: "bg-rose-500/15 text-rose-700 dark:text-rose-300 border-rose-500/30",
  ROLLBACK_CONFLICT: "bg-rose-500/15 text-rose-700 dark:text-rose-300 border-rose-500/30",
  Blocked: "bg-orange-500/15 text-orange-700 dark:text-orange-300 border-orange-500/30",
  BLOCKED: "bg-orange-500/15 text-orange-700 dark:text-orange-300 border-orange-500/30",
  "Timed out": "bg-orange-500/15 text-orange-700 dark:text-orange-300 border-orange-500/30",
  TIMED_OUT: "bg-orange-500/15 text-orange-700 dark:text-orange-300 border-orange-500/30",
  ROLLED_BACK: "bg-violet-500/15 text-violet-700 dark:text-violet-300 border-violet-500/30",
  CANCELLED: "bg-zinc-500/15 text-zinc-600 dark:text-zinc-400 border-zinc-500/30",
  verified: "bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border-emerald-500/30",
  plausible: "bg-sky-500/15 text-sky-700 dark:text-sky-300 border-sky-500/30",
  unverified: "bg-amber-500/15 text-amber-700 dark:text-amber-300 border-amber-500/30",
};

export const StatusBadge: React.FC<{ value: string; className?: string }> = ({
  value,
  className = "",
}) => {
  const style =
    STYLE_MAP[value] ||
    "bg-indigo-500/15 text-indigo-700 dark:text-indigo-300 border-indigo-500/30";
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 text-xs font-medium rounded border ${style} ${className}`}
    >
      {value}
    </span>
  );
};
