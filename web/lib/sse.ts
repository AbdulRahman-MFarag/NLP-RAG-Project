// Server-sent events over POST (CONTRACT.md §10). EventSource only supports GET, so this reads the
// response body by hand: events are separated by a blank line, each with `event:` and `data:` lines.

import type { SSEEvent } from "./types";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
    this.name = "ApiError";
  }
}

/** Build an ApiError from a failed response, using FastAPI's {"detail": ...} message when present. */
export async function errorFrom(response: Response): Promise<ApiError> {
  const text = await response.text();
  let message = text || response.statusText;
  try {
    const detail = JSON.parse(text)?.detail;
    if (typeof detail === "string") message = detail;
    else if (detail) message = JSON.stringify(detail); // 422 validation errors are a list
  } catch {
    // not JSON: keep the raw text
  }
  return new ApiError(response.status, message);
}

/** Parse one raw event block ("event: x\ndata: {...}") into an SSEEvent, or null if it has no data. */
export function parseEventBlock(block: string): SSEEvent | null {
  let event = "message";
  const dataLines: string[] = [];
  for (const line of block.split("\n")) {
    if (line.startsWith("event:")) event = line.slice(6).trim();
    else if (line.startsWith("data:")) dataLines.push(line.slice(5).trimStart());
  }
  if (dataLines.length === 0) return null;
  return { event, data: JSON.parse(dataLines.join("\n")) } as SSEEvent;
}

/**
 * POST `body` as JSON to `url` and call `onEvent` for every SSE event until the stream ends.
 * Throws ApiError for an HTTP error before streaming starts (404, 409, 422, ...).
 */
export async function streamSSE(
  url: string,
  body: unknown,
  onEvent: (event: SSEEvent) => void,
  signal?: AbortSignal,
): Promise<void> {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify(body),
    signal,
  });
  if (!response.ok || !response.body) {
    throw await errorFrom(response);
  }

  const reader = response.body.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += decoder.decode(value, { stream: true }).replace(/\r\n/g, "\n");
    let boundary = buffer.indexOf("\n\n");
    while (boundary !== -1) {
      const parsed = parseEventBlock(buffer.slice(0, boundary));
      buffer = buffer.slice(boundary + 2);
      if (parsed) onEvent(parsed);
      boundary = buffer.indexOf("\n\n");
    }
  }
  const last = parseEventBlock(buffer.trim()); // a final event without a trailing blank line
  if (last) onEvent(last);
}
