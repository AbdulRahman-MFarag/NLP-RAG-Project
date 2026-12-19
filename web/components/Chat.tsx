"use client";

import { useEffect, useRef, useState } from "react";
import ReactMarkdown from "react-markdown";
import rehypeHighlight from "rehype-highlight";

import type { ChatMessage, Status } from "@/hooks/useTutor";
import type { SourceRef } from "@/lib/types";

const CODE_SPANS = /(```[\s\S]*?```|`[^`\n]*`)/; // fenced blocks and inline code: never touched
const CITATION = /\[(\d+)\](?!\()/g; // [3], but not the [text](url) of an existing link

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
  const place = source.heading || (source.section !== "body" ? source.section : "");
  const page = source.page_start ? `, p. ${source.page_start}` : "";
  return [source.title, place].filter(Boolean).join(" › ") + page;
}

function Message({ message }: { message: ChatMessage }) {
  if (message.role === "student") {
    return (
      <div className="ml-auto max-w-[80%] whitespace-pre-wrap rounded-2xl bg-blue-600 px-4 py-2 text-white">
        {message.text}
      </div>
    );
  }
  if (message.note) {
    return <div className="max-w-[80%] text-sm italic text-zinc-500">{message.text}</div>;
  }
  return (
    <div className="max-w-[90%] rounded-2xl border border-zinc-200 px-4 py-3 dark:border-zinc-800">
      {message.lowConfidence && (
        <div className="mb-2 text-xs font-medium text-amber-600">Low confidence: limited supporting material.</div>
      )}
      <div className="markdown">
        <ReactMarkdown rehypePlugins={[rehypeHighlight]}>{linkCitations(message.text, message.id)}</ReactMarkdown>
      </div>
      {message.sources && message.sources.length > 0 && (
        <ol className="mt-3 space-y-1 border-t border-zinc-200 pt-2 text-xs text-zinc-500 dark:border-zinc-800">
          {message.sources.map((source) => (
            <li key={source.n} id={`source-${message.id}-${source.n}`}>
              [{source.n}] {sourceLabel(source)}
            </li>
          ))}
        </ol>
      )}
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
  const bottom = useRef<HTMLDivElement>(null);
  const locked = status === "streaming" || status === "paused";

  useEffect(() => bottom.current?.scrollIntoView({ behavior: "smooth" }), [messages, status]);

  function submit() {
    if (locked || !draft.trim()) return;
    onAsk(draft);
    setDraft("");
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex-1 space-y-4 overflow-y-auto pb-4">
        {messages.length === 0 && (
          <p className="text-zinc-500">
            Ask about a data structure or algorithm, ask for a hint on a problem, or paste C++ code to debug.
          </p>
        )}
        {messages.map((message) => (
          <Message key={message.id} message={message} />
        ))}
        {status === "streaming" && <div className="text-sm text-zinc-500">Thinking…</div>}
        <div ref={bottom} />
      </div>
      <form
        className="flex gap-2 border-t border-zinc-200 pt-3 dark:border-zinc-800"
        onSubmit={(event) => {
          event.preventDefault();
          submit();
        }}
      >
        <textarea
          className="min-h-[44px] flex-1 resize-y rounded border border-zinc-300 px-3 py-2 font-mono text-sm dark:border-zinc-700 dark:bg-zinc-900"
          placeholder={status === "paused" ? "Answer the panel below to continue." : "Ask a C++ DSA question…"}
          value={draft}
          disabled={locked}
          rows={2}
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
          className="rounded bg-blue-600 px-4 text-white disabled:opacity-50"
          disabled={locked || !draft.trim()}
        >
          Send
        </button>
      </form>
    </div>
  );
}
