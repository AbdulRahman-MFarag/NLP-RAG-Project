// The four API calls the page needs (CONTRACT.md §10).

import { ApiError, streamSSE } from "./sse";
import type { ResumeValue, SSEEvent, StateResponse } from "./types";

export const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

async function getJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, init);
  if (!response.ok) throw new ApiError(response.status, (await response.text()) || response.statusText);
  return response.json() as Promise<T>;
}

export async function createThread(): Promise<string> {
  const { thread_id } = await getJson<{ thread_id: string }>("/threads", { method: "POST" });
  return thread_id;
}

export function sendMessage(
  threadId: string,
  question: string,
  onEvent: (event: SSEEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  return streamSSE(`${API_URL}/threads/${threadId}/messages`, { question }, onEvent, signal);
}

export function resume(
  threadId: string,
  value: ResumeValue,
  onEvent: (event: SSEEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  return streamSSE(`${API_URL}/threads/${threadId}/resume`, { value }, onEvent, signal);
}

export function getState(threadId: string): Promise<StateResponse> {
  return getJson<StateResponse>(`/threads/${threadId}/state`);
}
