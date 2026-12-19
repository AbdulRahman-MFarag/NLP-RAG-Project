"use client";

import { useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import rehypeHighlight from "rehype-highlight";

import type { ChatMessage, Status } from "@/hooks/useTutor";
import { enter, useGSAP } from "@/lib/motion";
import type { SourceRef } from "@/lib/types";

const CODE_SPANS = /(```[\s\S]*?```|`[^`\n]*`)/; // fenced blocks and inline code: never touched
const CITATION = /\[(\d+)\](?!\()/g; // [3], but not the [text](url) of an existing link

/** Starter questions, one per help mode, so a first-time reader sees what the tutor does. */
const STARTERS = [
  { mode: "explain", text: "How does binary search work, and why is it O(log n)?" },
  { mode: "hint", text: "Give me a hint for finding two numbers that sum to a target." },
  { mode: "debug", text: "My code doesn't work, can you help?" },
  { mode: "full solution", text: "Give me the full solution for reversing a linked list." },
];

/** Turn [n] citations into links to the message's source list, leaving code (e.g. a[1]) alone. */
export function linkCitations(markdown: string, messageId: number): string {
  return markdown
    .split(CODE_SPANS)
    .map((part, index) =>
      index % 2 === 1 ? part : part.replace(CITATION, (_, n) => `[\\[${n}\\]](#source-${messageId}-${n})`),
    )
    .join("");
}

function sourceLabel(source: SourceRef): string {
  const place = source.heading && source.heading !== source.title ? source.heading : "";
  const page = source.page_start ? ` · p. ${source.page_start}` : "";
  return [source.title, place].filter(Boolean).join(" › ") + page;
}

function Message({ message }: { message: ChatMessage }) {
  if (message.role === "student") {
    return (
      <div data-message={message.id} className="ml-auto max-w-[85%]">
        <div className="whitespace-pre-wrap rounded-2xl rounded-br-md border border-accent/30 bg-accent-soft px-4 py-2.5 text-[15px] leading-relaxed">
          {message.text}
        </div>
      </div>
    );
  }
  if (message.note) {
    return (
      <div data-message={message.id} className="flex items-start gap-2 text-sm text-muted">
        <span className="mt-0.5 font-mono text-route-clarify">⏸</span>
        <span>{message.text}</span>
      </div>
    );
  }
  return (
    <article data-message={message.id} className="rounded-2xl border border-line bg-panel/80 px-5 py-4 shadow-[0_1px_0_rgb(255_255_255/0.03)_inset]">
      <header className="mb-3 flex items-center gap-2 font-mono text-[11px] uppercase tracking-[0.14em] text-faint">
        <span>Tutor</span>
        {message.mode && (
          <span className="rounded-full border border-line-strong px-2 py-0.5 text-muted">{message.mode}</span>
        )}
      </header>
      {message.lowConfidence && (
        <div className="mb-3 rounded-lg border border-route-clarify/30 bg-route-clarify/10 px-3 py-1.5 text-xs text-route-clarify">
          Low confidence: limited supporting material.
        </div>
      )}
      <div className="markdown text-[15px]">
        <ReactMarkdown rehypePlugins={[rehypeHighlight]}>{linkCitations(message.text, message.id)}</ReactMarkdown>
      </div>
      {message.sources && message.sources.length > 0 && (
        <ol className="mt-4 flex flex-wrap gap-2 border-t border-line pt-3">
          {message.sources.map((source) => (
            <li
              key={source.n}
              id={`source-${message.id}-${source.n}`}
              className="rounded-md border border-line bg-raised px-2 py-1 text-xs text-muted target:border-accent target:text-text"
            >
              <span className="mr-1 font-mono text-accent">[{source.n}]</span>
              {sourceLabel(source)}
            </li>
          ))}
        </ol>
      )}
    </article>
  );
}

function EmptyState({ onAsk }: { onAsk: (question: string) => void }) {
  const root = useRef<HTMLDivElement>(null);
  useGSAP(() => enter("[data-enter]", { stagger: 0.07, y: 14 }), { scope: root });
  return (
    <div ref={root} className="flex flex-col justify-center py-10">
      <p data-enter className="font-mono text-xs uppercase tracking-[0.2em] text-accent">
        Data structures &amp; algorithms · C++
      </p>
      <h2 data-enter className="mt-3 text-3xl font-semibold tracking-tight sm:text-4xl">
        Learn the idea, not just the answer.
      </h2>
      <p data-enter className="mt-3 max-w-xl text-muted">
        Ask for an explanation, a hint that moves you forward without giving it away, a second pair of eyes on your
        code, or a full solution once you are ready. Every answer cites the textbook it came from.
      </p>
      <div className="mt-8 grid gap-3 sm:grid-cols-2">
        {STARTERS.map((starter) => (
          <button
            key={starter.mode}
            data-enter
            type="button"
            onClick={() => onAsk(starter.text)}
            className="group rounded-xl border border-line bg-panel/70 p-4 text-left transition-colors hover:border-accent/50 hover:bg-raised"
          >
            <span className="font-mono text-[11px] uppercase tracking-[0.14em] text-faint group-hover:text-accent">
              {starter.mode}
            </span>
            <span className="mt-1.5 block text-sm leading-snug">{starter.text}</span>
          </button>
        ))}
      </div>
    </div>
  );
}

function Thinking() {
  return (
    <div className="flex items-center gap-2 font-mono text-xs text-muted" aria-live="polite">
      <span className="flex gap-1">
        {[0, 1, 2].map((dot) => (
          <span
            key={dot}
            className="h-1.5 w-1.5 animate-pulse rounded-full bg-accent motion-reduce:animate-none"
            style={{ animationDelay: `${dot * 150}ms` }}
          />
        ))}
      </span>
      thinking — follow the steps on the right
    </div>
  );
}

export function Chat({
  messages,
  status,
  onAsk,
}: {
  messages: ChatMessage[];
  status: Status;
  onAsk: (question: string) => void;
}) {
  const [draft, setDraft] = useState("");
  const list = useRef<HTMLDivElement>(null);
  const animatedUpTo = useRef(0);
  const locked = status === "streaming" || status === "paused";

  // Animate only the messages that are new since the last render, then keep the newest in view.
  useGSAP(
    () => {
      const fresh = messages.filter((message) => message.id > animatedUpTo.current);
      animatedUpTo.current = messages.at(-1)?.id ?? 0;
      if (fresh.length > 0) enter(fresh.map((message) => `[data-message="${message.id}"]`).join(","));
      list.current?.scrollTo({ top: list.current.scrollHeight, behavior: "smooth" });
    },
    { dependencies: [messages, status], scope: list },
  );

  function submit() {
    if (locked || !draft.trim()) return;
    onAsk(draft);
    setDraft("");
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div ref={list} className="min-h-0 flex-1 overflow-y-auto">
        <div className="mx-auto flex max-w-3xl flex-col gap-5 px-1 pb-6">
          {messages.length === 0 && status !== "streaming" && <EmptyState onAsk={onAsk} />}
          {messages.map((message) => (
            <Message key={message.id} message={message} />
          ))}
          {status === "streaming" && <Thinking />}
        </div>
      </div>
      <form
        className="mx-auto w-full max-w-3xl"
        onSubmit={(event) => {
          event.preventDefault();
          submit();
        }}
      >
        <div className="flex items-end gap-2 rounded-2xl border border-line bg-panel p-2 transition-colors focus-within:border-accent/60">
          <textarea
            className="max-h-48 min-h-[44px] flex-1 resize-none bg-transparent px-3 py-2.5 font-mono text-sm leading-relaxed outline-none placeholder:text-faint"
            placeholder={status === "paused" ? "Answer the panel below to continue…" : "Ask a DSA question or paste your C++…"}
            value={draft}
            disabled={locked}
            rows={1}
            aria-label="Your question"
            onChange={(event) => setDraft(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter" && !event.shiftKey) {
                event.preventDefault();
                submit();
              }
            }}
          />
          <button
            type="submit"
            className="rounded-xl bg-accent px-4 py-2.5 text-sm font-medium text-black transition-colors hover:bg-accent/90 disabled:cursor-not-allowed disabled:bg-raised disabled:text-faint"
            disabled={locked || !draft.trim()}
          >
            Send
          </button>
        </div>
        <p className="mt-2 px-2 font-mono text-[11px] text-faint">Enter to send · Shift + Enter for a new line</p>
      </form>
    </div>
  );
}
