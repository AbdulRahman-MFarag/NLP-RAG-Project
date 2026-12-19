"use client";

// Chat on the left, live trace on the right. Everything stateful lives in useTutor().
// Stage 7.3 renders its pause panels in the slots below, using `tutor.pending`, `role` and
// `tutor.resume(value)` (CONTRACT.md §5 for the payloads and resume values).

import { useState } from "react";

import { Chat } from "@/components/Chat";
import { TracePanel } from "@/components/TracePanel";
import { useTutor } from "@/hooks/useTutor";

export type Role = "student" | "ta";

export default function Home() {
  const tutor = useTutor();
  const [role, setRole] = useState<Role>("student");
  const pending = tutor.status === "paused" ? tutor.pending : null;

  return (
    <div className="flex h-screen flex-col">
      <header className="flex items-center justify-between border-b border-zinc-200 px-6 py-3 dark:border-zinc-800">
        <h1 className="text-lg font-semibold">C++ DSA Teaching Assistant</h1>
        <div className="flex items-center gap-3 text-sm">
          <button
            type="button"
            className="rounded border border-zinc-300 px-3 py-1 hover:bg-zinc-100 disabled:opacity-50 dark:border-zinc-700 dark:hover:bg-zinc-800"
            onClick={() => tutor.newProblem()}
            disabled={tutor.status === "streaming"}
          >
            New problem
          </button>
          <div className="flex overflow-hidden rounded border border-zinc-300 dark:border-zinc-700" role="group">
            {(["student", "ta"] as const).map((option) => (
              <button
                key={option}
                type="button"
                aria-pressed={role === option}
                className={`px-3 py-1 ${role === option ? "bg-zinc-900 text-white dark:bg-zinc-100 dark:text-zinc-900" : ""}`}
                onClick={() => setRole(option)}
              >
                {option === "student" ? "Student" : "TA"}
              </button>
            ))}
          </div>
        </div>
      </header>

      <main className="grid min-h-0 flex-1 grid-cols-1 lg:grid-cols-[1fr_380px]">
        <section className="flex min-h-0 flex-col p-6">
          <Chat messages={tutor.messages} status={tutor.status} onAsk={tutor.ask} />

          {tutor.error && (
            <div className="mt-3 rounded border border-red-300 bg-red-50 px-3 py-2 text-sm text-red-900 dark:bg-red-950 dark:text-red-100">
              {tutor.error}
            </div>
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
        </section>

        <aside className="hidden overflow-y-auto border-l border-zinc-200 p-6 lg:block dark:border-zinc-800">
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
    <div className="mt-3 rounded border border-dashed border-zinc-300 px-3 py-2 text-sm text-zinc-500 dark:border-zinc-700">
      Paused on the {children}: the panel arrives in stage 7.3.
    </div>
  );
}
