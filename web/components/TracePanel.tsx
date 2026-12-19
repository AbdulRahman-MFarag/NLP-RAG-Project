"use client";

import { useRef } from "react";

import type { Status } from "@/hooks/useTutor";
import { enter, useGSAP } from "@/lib/motion";
import type { PausePayload, Route, StateSummary } from "@/lib/types";

// Plan 7.2 step 7: chat grey, out-of-scope red, clarify orange, retrieve blue.
const ROUTE_COLOUR: Record<Route, string> = {
  chat: "text-route-chat bg-route-chat",
  out_of_scope: "text-route-out bg-route-out",
  clarify: "text-route-clarify bg-route-clarify",
  retrieve: "text-route-retrieve bg-route-retrieve",
};

// Colour of the node name at the start of each trace line.
const NODE_COLOUR: Record<string, string> = {
  router: "text-accent",
  retrieve: "text-route-retrieve",
  grade_docs: "text-route-retrieve",
  rewrite: "text-route-clarify",
  generate: "text-text",
  check_code: "text-ok",
  grade_answer: "text-ok",
  review: "text-route-clarify",
  solution_gate: "text-route-clarify",
  clarify: "text-route-clarify",
  deliver: "text-ok",
  chat: "text-route-chat",
};

/** Filled dots for the hints given so far, e.g. ●●○ for 2 of 3. */
export function hintDots(level: number, max: number): string {
  return "●".repeat(Math.min(level, max)) + "○".repeat(Math.max(max - level, 0));
}

function Cell({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="rounded-lg border border-line bg-panel/70 px-3 py-2">
      <div className="font-mono text-[10px] uppercase tracking-[0.14em] text-faint">{label}</div>
      <div className="mt-1 text-sm">{children}</div>
    </div>
  );
}

function Instruments({ badges }: { badges: StateSummary }) {
  const check = badges.code_check;
  const code = !("ran" in check) || !check.ran ? "—" : check.ok ? "compiles" : "errors";
  const codeColour = code === "compiles" ? "text-ok" : code === "errors" ? "text-bad" : "text-muted";
  return (
    <div className="grid grid-cols-2 gap-2">
      <Cell label="Route">
        {badges.route ? (
          <span className={`inline-flex items-center gap-2 ${ROUTE_COLOUR[badges.route].split(" ")[0]}`}>
            <span className={`h-2 w-2 rounded-full ${ROUTE_COLOUR[badges.route].split(" ")[1]}`} />
            {badges.route.replace(/_/g, " ")}
          </span>
        ) : (
          <span className="text-muted">—</span>
        )}
      </Cell>
      <Cell label="Help mode">{badges.route === "retrieve" ? badges.help_mode?.replace("_", " ") : "—"}</Cell>
      <Cell label="Hints">
        <span className="font-mono tracking-[0.2em] text-accent">{hintDots(badges.hint_level, badges.max_hint_level)}</span>
      </Cell>
      <Cell label="Router confidence">
        <div className="flex items-center gap-2">
          <div className="h-1 flex-1 overflow-hidden rounded-full bg-line">
            <div className="h-full rounded-full bg-accent" style={{ width: `${Math.round(badges.route_confidence * 100)}%` }} />
          </div>
          <span className="font-mono text-xs">{badges.route_confidence.toFixed(2)}</span>
        </div>
      </Cell>
      <Cell label="Retries">
        <span className="font-mono">
          {badges.retry_count} / {badges.max_retries}
        </span>
      </Cell>
      <Cell label="Code check">
        <span className={codeColour}>{code}</span>
      </Cell>
      {badges.low_confidence && (
        <div className="col-span-2 rounded-lg border border-route-clarify/30 bg-route-clarify/10 px-3 py-2 text-xs text-route-clarify">
          Low confidence: the answer is flagged for the student.
        </div>
      )}
    </div>
  );
}

function TraceLine({ line, index, latest }: { line: string; index: number; latest: boolean }) {
  const [node, ...rest] = line.split(":");
  const name = node.split(" ")[0];
  return (
    <li data-line={index} className="relative flex gap-3 pl-5">
      <span
        className={`absolute left-0 top-[7px] h-[7px] w-[7px] rounded-full border ${
          latest ? "border-accent bg-accent shadow-[0_0_10px_var(--accent)]" : "border-line-strong bg-bg"
        }`}
      />
      <span className="w-5 shrink-0 text-right text-faint">{index + 1}</span>
      <span className="min-w-0 break-words">
        <span className={NODE_COLOUR[name] ?? "text-text"}>{node}</span>
        {rest.length > 0 && <span className="text-muted">:{rest.join(":")}</span>}
      </span>
    </li>
  );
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
  const root = useRef<HTMLDivElement>(null);
  const shownLines = useRef(0);
  const paused = Boolean(pending) && status === "paused";

  // New trace lines slide in one by one; a cleared trace (a new question) starts over.
  useGSAP(
    () => {
      if (trace.length < shownLines.current) shownLines.current = 0;
      const fresh = trace.slice(shownLines.current).map((_, offset) => `[data-line="${shownLines.current + offset}"]`);
      shownLines.current = trace.length;
      if (fresh.length > 0) enter(fresh.join(","), { x: -8, y: 0, duration: 0.35 });
    },
    { dependencies: [trace], scope: root },
  );
  useGSAP(() => enter("[data-banner]", { y: -8, duration: 0.3 }), { dependencies: [paused, resumed], scope: root });

  return (
    <div ref={root} className="space-y-6">
      <section>
        <h2 className="mb-3 font-mono text-[11px] uppercase tracking-[0.18em] text-faint">This turn</h2>
        {badges ? (
          <Instruments badges={badges} />
        ) : (
          <p className="text-sm text-muted">
            Ask a question to see how it is routed, which help mode is chosen, and every step the tutor takes.
          </p>
        )}
      </section>

      {paused && (
        <div data-banner className="rounded-lg border border-route-clarify/40 bg-route-clarify/10 px-3 py-2 text-sm text-route-clarify">
          ⏸ Paused: waiting for {pending?.kind === "review" ? "the TA" : "the student"}
        </div>
      )}
      {!pending && resumed && status === "streaming" && (
        <div data-banner className="rounded-lg border border-ok/40 bg-ok/10 px-3 py-2 text-sm text-ok">
          ▶ Resumed
        </div>
      )}

      <section>
        <h2 className="mb-3 font-mono text-[11px] uppercase tracking-[0.18em] text-faint">Steps</h2>
        {trace.length === 0 ? (
          <p className="font-mono text-xs text-faint">no steps yet</p>
        ) : (
          <ol className="relative space-y-2 font-mono text-xs leading-5 before:absolute before:bottom-1 before:left-[3px] before:top-2 before:w-px before:bg-line">
            {trace.map((line, index) => (
              <TraceLine key={index} line={line} index={index} latest={index === trace.length - 1} />
            ))}
          </ol>
        )}
      </section>
    </div>
  );
}
