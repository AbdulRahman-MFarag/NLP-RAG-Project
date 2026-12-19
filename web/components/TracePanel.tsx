"use client";

import type { Status } from "@/hooks/useTutor";
import type { PausePayload, Route, StateSummary } from "@/lib/types";

const ROUTE_COLOURS: Record<Route, string> = {
  chat: "bg-zinc-200 text-zinc-800 dark:bg-zinc-700 dark:text-zinc-100",
  out_of_scope: "bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-100",
  clarify: "bg-orange-100 text-orange-800 dark:bg-orange-900 dark:text-orange-100",
  retrieve: "bg-blue-100 text-blue-800 dark:bg-blue-900 dark:text-blue-100",
};

function Badge({ label, value, className = "" }: { label: string; value: string; className?: string }) {
  return (
    <div className="flex items-center justify-between gap-3 text-sm">
      <span className="text-zinc-500">{label}</span>
      <span className={`rounded px-2 py-0.5 font-medium ${className}`}>{value}</span>
    </div>
  );
}

/** Filled dots for the hints given so far, e.g. ●●○ for 2 of 3. */
export function hintDots(level: number, max: number): string {
  return "●".repeat(Math.min(level, max)) + "○".repeat(Math.max(max - level, 0));
}

function codeCheckLabel(summary: StateSummary): string {
  const check = summary.code_check;
  if (!("ran" in check) || !check.ran) return "—";
  return check.ok ? "✅" : "❌";
}

export function TracePanel({
  trace,
  badges,
  pending,
  status,
  resumed,
}: {
  trace: string[];
  badges: StateSummary | null;
  pending: PausePayload | null;
  status: Status;
  resumed: boolean;
}) {
  const waitingFor = pending?.kind === "review" ? "the TA" : "the student";
  return (
    <div className="space-y-5">
      <h2 className="text-sm font-semibold uppercase tracking-wide text-zinc-500">What the tutor is doing</h2>

      {badges ? (
        <div className="space-y-2">
          {badges.route && (
            <Badge label="Route" value={badges.route.replace("_", " ")} className={ROUTE_COLOURS[badges.route]} />
          )}
          {badges.help_mode && <Badge label="Help mode" value={badges.help_mode.replace("_", " ")} />}
          <Badge label="Hints" value={hintDots(badges.hint_level, badges.max_hint_level)} />
          <Badge label="Router confidence" value={badges.route_confidence.toFixed(2)} />
          <Badge label="Retries" value={`${badges.retry_count} / ${badges.max_retries}`} />
          <Badge label="Code check" value={codeCheckLabel(badges)} />
          {badges.low_confidence && <Badge label="Confidence" value="low" className="bg-amber-100 text-amber-800" />}
        </div>
      ) : (
        <p className="text-sm text-zinc-500">Ask a question to see the route, the help mode and every step.</p>
      )}

      {pending && status === "paused" && (
        <div className="rounded border border-amber-300 bg-amber-50 px-3 py-2 text-sm text-amber-900 dark:bg-amber-950 dark:text-amber-100">
          ⏸ Paused: waiting for {waitingFor}
        </div>
      )}
      {!pending && resumed && status === "streaming" && (
        <div className="rounded border border-green-300 bg-green-50 px-3 py-2 text-sm text-green-900 dark:bg-green-950 dark:text-green-100">
          ▶ Resumed
        </div>
      )}

      <ol className="space-y-1 font-mono text-xs">
        {trace.map((line, index) => (
          <li key={index} className="flex gap-2">
            <span className="w-5 shrink-0 text-right text-zinc-400">{index + 1}</span>
            <span className="break-words">{line}</span>
          </li>
        ))}
      </ol>
    </div>
  );
}
