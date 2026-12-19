"use client";

// Chat on the left, live trace on the right. Everything stateful lives in useTutor().
// Stage 7.3 renders its pause panels in the slots below, using `tutor.pending`, `role` and
// `tutor.resume(value)` (CONTRACT.md §5 for the payloads and resume values).

import { useState } from "react";

import { Chat } from "@/components/Chat";
import { TracePanel } from "@/components/TracePanel";
import { type Status, useTutor } from "@/hooks/useTutor";

export type Role = "student" | "ta";

const STATUS_LABEL: Record<Status, { text: string; dot: string }> = {
  idle: { text: "ready", dot: "bg-ok" },
  streaming: { text: "thinking", dot: "bg-accent animate-pulse motion-reduce:animate-none" },
  paused: { text: "paused", dot: "bg-route-clarify" },
  error: { text: "error", dot: "bg-bad" },
};

export default function Home() {
  const tutor = useTutor();
  const [role, setRole] = useState<Role>("student");
  const pending = tutor.status === "paused" ? tutor.pending : null;
  const status = STATUS_LABEL[tutor.status];

  return (
    <div className="flex h-screen flex-col">
      <header className="flex items-center justify-between gap-4 border-b border-line px-5 py-3 backdrop-blur">
        <div className="flex items-baseline gap-3">
          <h1 className="font-mono text-[15px] font-semibold tracking-tight">
            cpp<span className="text-accent">·</span>tutor<span className="cursor ml-0.5 text-accent">▍</span>
          </h1>
          <span className="hidden text-sm text-muted sm:inline">teaching assistant for DSA in C++</span>
        </div>
        <div className="flex items-center gap-2 text-sm">
          <span className="hidden items-center gap-2 rounded-full border border-line px-3 py-1 font-mono text-xs text-muted md:inline-flex">
            <span className={`h-1.5 w-1.5 rounded-full ${status.dot}`} />
            {status.text}
          </span>
          <button
            type="button"
            className="rounded-full border border-line px-3 py-1 text-muted transition-colors hover:border-line-strong hover:text-text disabled:opacity-40"
            onClick={() => tutor.newProblem()}
            disabled={tutor.status === "streaming"}
          >
            New problem
          </button>
          <div className="flex rounded-full border border-line p-0.5" role="group" aria-label="View as">
            {(["student", "ta"] as const).map((option) => (
              <button
                key={option}
                type="button"
                aria-pressed={role === option}
                className={`rounded-full px-3 py-0.5 transition-colors ${
                  role === option ? "bg-text text-bg" : "text-muted hover:text-text"
                }`}
                onClick={() => setRole(option)}
              >
                {option === "student" ? "Student" : "TA"}
              </button>
            ))}
          </div>
        </div>
      </header>

      <main className="grid min-h-0 flex-1 grid-cols-1 lg:grid-cols-[minmax(0,1fr)_400px]">
        <section className="flex min-h-0 flex-col px-5 pb-4 pt-6">
          <Chat messages={tutor.messages} status={tutor.status} onAsk={tutor.ask} />

          <div className="mx-auto w-full max-w-3xl">
            {tutor.error && (
              <div className="mt-3 rounded-lg border border-bad/40 bg-bad/10 px-3 py-2 text-sm text-bad">{tutor.error}</div>
            )}

            {/* Pause slots, rendered by pending.kind (CONTRACT.md §5): */}
            {pending?.kind === "clarification" && (
              <PauseSlot>{/* 7.3 ClarifyBox: tutor.resume({ clarification }) */}clarifying question</PauseSlot>
            )}
            {pending?.kind === "solution_gate" && (
              <PauseSlot>{/* 7.3 SolutionGate: tutor.resume({ choice: "full" | "hint" }) */}solution gate</PauseSlot>
            )}
            {pending?.kind === "review" && (
              <PauseSlot>
                {/* 7.3 ReviewPanel (role === "ta"): tutor.resume({ action: "approve" | "edit" | "revise", ... }) */}
                TA review{role === "student" ? " (switch to TA to review)" : ""}
              </PauseSlot>
            )}
          </div>
        </section>

        <aside className="hidden min-h-0 overflow-y-auto border-l border-line bg-panel/40 px-5 py-6 lg:block">
          <TracePanel
            trace={tutor.trace}
            badges={tutor.badges}
            pending={tutor.pending}
            status={tutor.status}
            resumed={tutor.resumed}
          />
        </aside>
      </main>
    </div>
  );
}

/** Placeholder frame for a 7.3 pause panel; 7.3 replaces the contents. */
function PauseSlot({ children }: { children: React.ReactNode }) {
  return (
    <div className="mt-3 rounded-xl border border-dashed border-line-strong px-4 py-3 font-mono text-xs text-muted">
      Paused on the {children}: the panel arrives in stage 7.3.
    </div>
  );
}
