"use client";

// The page's only state container (decision: docs/decisions/7.2-web-client.md). It owns the thread,
// turns SSE events into chat messages, trace lines and badges, and exposes three actions.

import { useCallback, useEffect, useRef, useState } from "react";

import { createThread, getState, resume as resumeThread, sendMessage } from "@/lib/api";
import { ApiError } from "@/lib/sse";
import type { PausePayload, ResumeValue, SourceRef, SSEEvent, StateSummary } from "@/lib/types";

export type Status = "idle" | "streaming" | "paused" | "error";

export interface ChatMessage {
  id: number;
  role: "student" | "tutor";
  text: string;
  sources?: SourceRef[];
  lowConfidence?: boolean;
  note?: boolean; // a short status line from the tutor (e.g. "waiting for the TA"), not an answer
  mode?: string; // what kind of answer this is: "hint", "explain", "chat", "out of scope", ...
}

/** The label shown on an answer: the help mode for retrieve turns, otherwise the route. */
function answerMode(summary: StateSummary): string | undefined {
  if (summary.route === "retrieve") return summary.help_mode?.replace("_", " ");
  return summary.route?.replace(/_/g, " ");
}

const THREAD_KEY = "tutor.threadId";

/** What the tutor says in the chat when the graph pauses. */
function pauseNote(pending: PausePayload): string {
  if (pending.kind === "clarification") return pending.clarifying_question;
  if (pending.kind === "solution_gate") return "Do you want the full solution now, or a hint first?";
  return "Your answer is waiting for a teaching assistant to review it.";
}

/** How a resume shows up in the chat, or null when it is a TA action rather than the student's words. */
function resumeText(value: ResumeValue): string | null {
  if ("clarification" in value) return value.clarification;
  if ("choice" in value) return value.choice === "full" ? "Show me the full solution." : "Just a hint, please.";
  return null;
}

export function useTutor() {
  const [threadId, setThreadId] = useState<string | null>(null);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [trace, setTrace] = useState<string[]>([]);
  const [badges, setBadges] = useState<StateSummary | null>(null);
  const [pending, setPending] = useState<PausePayload | null>(null);
  const [status, setStatus] = useState<Status>("idle");
  const [error, setError] = useState<string | null>(null);
  const [resumed, setResumed] = useState(false);
  const nextId = useRef(0);
  const abort = useRef<AbortController | null>(null);
  const finished = useRef(false); // set by the stream's final interrupt / done / error event

  const addMessage = useCallback((message: Omit<ChatMessage, "id">) => {
    nextId.current += 1;
    const id = nextId.current;
    setMessages((previous) => [...previous, { ...message, id }]);
  }, []);

  // Restore a conversation (for example one paused on the TA review) after a page reload.
  useEffect(() => {
    const saved = window.localStorage.getItem(THREAD_KEY);
    if (!saved) return;
    getState(saved)
      .then((state) => {
        setThreadId(saved);
        setTrace(state.trace);
        setBadges(state.summary);
        setPending(state.pending);
        setStatus(state.pending ? "paused" : "idle");
        if (state.pending) addMessage({ role: "tutor", text: pauseNote(state.pending), note: true });
      })
      .catch(() => window.localStorage.removeItem(THREAD_KEY)); // unknown thread: start fresh
  }, [addMessage]);

  const handleEvent = useCallback(
    (event: SSEEvent) => {
      if (event.event !== "node") finished.current = true;
      switch (event.event) {
        case "node":
          setTrace((lines) => [...lines, event.data.trace]);
          setBadges(event.data.summary);
          break;
        case "interrupt":
          setPending(event.data);
          setStatus("paused");
          addMessage({ role: "tutor", text: pauseNote(event.data), note: true });
          break;
        case "done":
          setBadges(event.data.summary);
          setPending(null);
          setStatus("idle");
          addMessage({
            role: "tutor",
            text: event.data.answer,
            sources: event.data.sources,
            lowConfidence: event.data.summary.low_confidence,
            mode: answerMode(event.data.summary),
          });
          break;
        case "error":
          setError(event.data.message);
          setStatus("error");
          break;
      }
    },
    [addMessage],
  );

  /** Run one streaming request; network and HTTP errors become the error status. */
  const stream = useCallback(async (request: (signal: AbortSignal) => Promise<void>) => {
    abort.current?.abort();
    const controller = new AbortController();
    abort.current = controller;
    setError(null);
    setStatus("streaming");
    finished.current = false;
    try {
      await request(controller.signal);
      if (!finished.current && !controller.signal.aborted) {
        setError("The server closed the stream before the answer was finished.");
        setStatus("error");
      }
    } catch (caught) {
      if (controller.signal.aborted) return;
      const message =
        caught instanceof ApiError ? `The server answered ${caught.status}: ${caught.message}` : String(caught);
      setError(message);
      setStatus("error");
    }
  }, []);

  const ensureThread = useCallback(async () => {
    if (threadId) return threadId;
    const created = await createThread();
    window.localStorage.setItem(THREAD_KEY, created);
    setThreadId(created);
    return created;
  }, [threadId]);

  const ask = useCallback(
    async (question: string) => {
      const text = question.trim();
      if (!text || status === "streaming" || status === "paused") return;
      addMessage({ role: "student", text });
      setTrace([]); // the server starts a fresh trace for every new question
      setResumed(false);
      await stream(async (signal) => sendMessage(await ensureThread(), text, handleEvent, signal));
    },
    [addMessage, ensureThread, handleEvent, status, stream],
  );

  const resume = useCallback(
    async (value: ResumeValue) => {
      if (!threadId || !pending) return;
      const shown = resumeText(value);
      if (shown) addMessage({ role: "student", text: shown });
      setPending(null);
      setResumed(true);
      await stream((signal) => resumeThread(threadId, value, handleEvent, signal));
    },
    [addMessage, handleEvent, pending, stream, threadId],
  );

  const newProblem = useCallback(async () => {
    abort.current?.abort();
    setMessages([]);
    setTrace([]);
    setBadges(null);
    setPending(null);
    setResumed(false);
    setError(null);
    setStatus("idle");
    try {
      const created = await createThread();
      window.localStorage.setItem(THREAD_KEY, created);
      setThreadId(created);
    } catch (caught) {
      setError(`Could not start a new conversation: ${String(caught)}`);
      setStatus("error");
    }
  }, []);

  return { threadId, messages, trace, badges, pending, status, error, resumed, ask, resume, newProblem };
}

export type Tutor = ReturnType<typeof useTutor>;
