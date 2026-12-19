// Page shell (stage 7.2 scaffold): chat on the left, trace on the right.
// The chat, trace and useTutor() hook arrive in the next 7.2 PR; 7.3 fills the pause slots.

export default function Home() {
  return (
    <div className="flex h-screen flex-col">
      <header className="flex items-center justify-between border-b border-zinc-200 px-6 py-3 dark:border-zinc-800">
        <h1 className="text-lg font-semibold">C++ DSA Teaching Assistant</h1>
        <div className="flex items-center gap-3 text-sm">
          <button type="button" className="rounded border px-3 py-1" disabled>
            New problem
          </button>
          <span className="text-zinc-500">Student / TA</span>
        </div>
      </header>

      <main className="grid flex-1 grid-cols-1 overflow-hidden lg:grid-cols-[1fr_380px]">
        <section className="flex flex-col overflow-hidden p-6">
          <div className="flex-1 text-zinc-500">Chat goes here (7.2).</div>

          {/* Pause slots, rendered by pending.kind (CONTRACT.md §5): */}
          {/* 7.3 ClarifyBox */}
          {/* 7.3 SolutionGate */}
          {/* 7.3 ReviewPanel */}
        </section>

        <aside className="hidden overflow-y-auto border-l border-zinc-200 p-6 lg:block dark:border-zinc-800">
          <div className="text-zinc-500">Trace panel goes here (7.2).</div>
        </aside>
      </main>
    </div>
  );
}
