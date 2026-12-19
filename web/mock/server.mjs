// Mock of the stage 7.1 API (CONTRACT.md §10) for building the web app before the real server
// exists: same endpoints, status codes and SSE events, with scripted answers. No dependencies.
//
//   npm run mock              # http://localhost:8000
//
// The question picks the journey (the plan's §3.1 examples):
//   "hi" / "what can you do"        -> chat
//   "python" / "javascript" / ...   -> out_of_scope (template refusal)
//   "my code doesn't work" (no ```) -> clarify pause -> debug -> TA review pause
//   "full" / "complete" / "solution"-> solution gate pause -> full solution -> TA review pause
//   "hint" / "stuck"                -> hint (the hint ladder advances; after 3 hints -> full solution)
//   anything else                   -> explain
// MOCK_REVIEW_ALL=true sends every answer to TA review, like REVIEW_ALL_ANSWERS=true on the server.

import { randomUUID } from "node:crypto";
import http from "node:http";

const PORT = Number(process.env.MOCK_PORT ?? 8000);
const REVIEW_ALL = process.env.MOCK_REVIEW_ALL === "true";
const MAX_RETRIES = 2;
const MAX_HINT_LEVEL = 3;
const STEP_DELAY_MS = 250;
const FENCE = "```";
const OUT_OF_SCOPE =
  "I'm a teaching assistant for data structures and algorithms in C++, so that's outside what I can help " +
  "with. If you have a DSA question, or code you're writing in C++, I'm happy to help.";
const SOURCES = [
  { n: 1, chunk_id: "cph:12", title: "Competitive Programmer's Handbook", heading: "Binary search",
    section: "body", source_id: "cph", doc_type: "book", page_start: 31 },
  { n: 2, chunk_id: "cpalgo:binary-search:0", title: "Binary search", heading: "Binary search",
    section: "body", source_id: "cpalgo", doc_type: "explanation", page_start: null },
];
const PROGRAM = `${FENCE}cpp
#include <bits/stdc++.h>
using namespace std;
int main() {
    int n, x;
    cin >> n >> x;
    vector<int> a(n);
    for (auto& v : a) cin >> v;
    int lo = 0, hi = n - 1;
    while (lo <= hi) {
        int mid = lo + (hi - lo) / 2;
        if (a[mid] == x) { cout << mid << '\\n'; return 0; }
        if (a[mid] < x) lo = mid + 1; else hi = mid - 1;
    }
    cout << -1 << '\\n';
}
${FENCE}`;
const HINTS = [
  "The array is sorted. What does comparing your target with the **middle** element tell you about where it can be? [1]",
  "Keep two indices, `lo` and `hi`, around the part that can still contain the target, and throw away half of it after every comparison. [1]",
  "Pseudocode: while lo <= hi: mid = lo + (hi - lo) / 2; if a[mid] == x return mid; if a[mid] < x: lo = mid + 1, else hi = mid - 1. [2]",
];

const threads = new Map();

function newThread() {
  return { route: null, confidence: 0, help_mode: null, hint_level: 0, retry_count: 0, low_confidence: false,
    code_check: {}, current_problem: "", trace: [], pending: null, continuation: null };
}

function summary(t) {
  return { route: t.route, route_confidence: t.confidence, help_mode: t.help_mode, hint_level: t.hint_level,
    retry_count: t.retry_count, max_retries: MAX_RETRIES, max_hint_level: MAX_HINT_LEVEL,
    low_confidence: t.low_confidence, code_check: t.code_check };
}

// ---- journeys: lists of steps --------------------------------------------------------------
// A step is {node, trace, set?} | {interrupt, resume(value) -> steps} | {done: answer}.

const node = (name, trace, set = {}) => ({ node: name, trace, set });
const router = (route, help_mode, confidence, extra = "") =>
  node("router", `router: ${route === "retrieve" ? `${route}/${help_mode}` : route} (${confidence.toFixed(2)}${extra})`,
    { route, help_mode, confidence });
const retrieval = (n, label) => [
  node("retrieve", `retrieve: ${n} docs for "binary search" (${label} filter)`),
  node("grade_docs", `grade_docs: ${n}/${n} relevant`),
];

function answerSteps(t, mode, answer, codeCheck) {
  const check = codeCheck ?? { ran: false, ok: null, errors: "", blocks: 0 };
  const compiles = check.ran ? (check.ok ? "yes" : "no") : "skipped";
  const steps = [
    node("generate", `generate: ${mode === "hint" ? `hint (level ${t.hint_level})` : mode}, 2 sources`),
    node("check_code", check.ran ? "check_code: ok" : "check_code: skipped (no code)", { code_check: check }),
    node("grade_answer", `grade_answer: 0.91 grounded leak=${mode === "hint" ? "no" : "n/a"} compiles=${compiles}`),
  ];
  if (REVIEW_ALL || mode === "full_solution" || mode === "debug") return [...steps, ...reviewSteps(t, mode, answer, check)];
  return [...steps, ...deliverSteps(t, mode, answer)];
}

function deliverSteps(t, mode, answer) {
  const line = mode === "hint" ? `deliver: sent (hint level now ${t.hint_level + 1})` : "deliver: sent";
  const set = mode === "hint" ? { hint_level: t.hint_level + 1 } : {};
  return [node("deliver", line, set), { done: answer }];
}

function reviewSteps(t, mode, answer, check) {
  return [
    {
      interrupt: { kind: "review", answer, sources: SOURCES, help_mode: mode, code_check: check,
        low_confidence: t.low_confidence, retry_count: t.retry_count },
      resume: (value) => {
        if (value?.action === "edit" && value.edited_answer) {
          return [node("review", "review: edited by the TA"), ...deliverSteps(t, mode, value.edited_answer)];
        }
        if (value?.action === "revise") {
          const retry = t.retry_count + 1;
          return [
            node("review", "review: changes requested"),
            node("rewrite", `rewrite #${retry}: "binary search ${mode} with the TA's changes"`, { retry_count: retry }),
            ...retrieval(2, mode === "hint" ? "hint" : mode),
            ...answerSteps(t, mode, `${answer}\n\n_Revised after the TA's feedback: ${value.feedback ?? ""}_`, check),
          ];
        }
        return [node("review", "review: approved"), ...deliverSteps(t, mode, answer)];
      },
    },
  ];
}

function hintSteps(t, followUp) {
  if (t.hint_level >= MAX_HINT_LEVEL) {
    return [router("retrieve", "full_solution", 0.93, ", follow-up, hints exhausted"), ...retrieval(2, "full_solution"),
      ...answerSteps(t, "full_solution", `You've used all ${MAX_HINT_LEVEL} hints, so here is the full solution [1]:\n\n${PROGRAM}`,
        { ran: true, ok: true, errors: "", blocks: 1 })];
  }
  return [router("retrieve", "hint", 0.95, `${followUp ? ", follow-up" : ""}, hint ${t.hint_level}`), ...retrieval(3, "hint"),
    ...answerSteps(t, "hint", HINTS[t.hint_level])];
}

function journey(t, question) {
  const q = question.toLowerCase();
  if (/^(hi|hello|hey)\b|what can you do/.test(q)) {
    return [router("chat", "explain", 0.97), node("chat", "chat: greeting"),
      { done: "Hi! I can **explain** data structures and algorithms, give **hints** step by step, **debug** your C++ code, and show a **full solution** after you confirm." }];
  }
  if (/python|javascript|java code|rust code|recipe/.test(q)) {
    return [router("out_of_scope", "explain", 0.95), node("chat", "chat: out of scope (template refusal)"), { done: OUT_OF_SCOPE }];
  }
  if (/(code|program).*(doesn'?t|does not|isn'?t) work|crash/.test(q) && !q.includes(FENCE)) {
    return [
      router("clarify", "debug", 0.9),
      node("make_clarifying_question", "clarify: question generated (58 chars)"),
      {
        interrupt: { kind: "clarification", question, clarifying_question: "Could you paste your code and the exact error message you see?" },
        resume: (value) => {
          const reply = typeof value?.clarification === "string" ? value.clarification.trim() : "";
          return [
            node("ask_user", reply ? `clarify: user replied (${reply.length} chars)` : "clarify: no usable reply (treated as empty)"),
            router("retrieve", "debug", 0.93, reply ? "" : ", already clarified"),
            ...retrieval(2, "debug"),
            ...answerSteps(t, "debug", "The bug is on the line `hi = mid;`: when `a[mid] > x` the middle element can never be the answer, so the range must shrink to `mid - 1`, otherwise the loop can run forever [1].\n\n```cpp\nelse hi = mid - 1;\n```",
              { ran: true, ok: true, errors: "", blocks: 1 }),
          ];
        },
      },
    ];
  }
  if (/hint|stuck/.test(q)) {
    const followUp = Boolean(t.current_problem) && /another|more|next|still/.test(q);
    if (!followUp) Object.assign(t, { current_problem: question, hint_level: 0 });
    return hintSteps(t, followUp);
  }
  if (/full|complete|solution/.test(q)) {
    Object.assign(t, { current_problem: question, hint_level: 0 });
    return [
      router("retrieve", "full_solution", 0.94),
      {
        interrupt: { kind: "solution_gate", problem: question, hint_level: 0 },
        resume: (value) => {
          if (value?.choice === "full") {
            return [node("solution_gate", "solution_gate: full solution confirmed"), ...retrieval(2, "full_solution"),
              ...answerSteps(t, "full_solution", `Here is a complete C++17 solution [1]. It runs in O(log n) time and O(1) extra space [2].\n\n${PROGRAM}`,
                { ran: true, ok: true, errors: "", blocks: 1 })];
          }
          return [node("solution_gate", value?.choice === "hint" ? "solution_gate: hint selected" : "solution_gate: defaulted to a hint"),
            ...retrieval(3, "hint"), ...answerSteps(t, "hint", HINTS[0])];
        },
      },
    ];
  }
  Object.assign(t, { current_problem: question, hint_level: 0 });
  return [router("retrieve", "explain", 0.96), ...retrieval(4, "explain"),
    ...answerSteps(t, "explain", "**Binary search** finds a value in a *sorted* array by comparing it with the middle element and discarding the half that cannot contain it [1]. Each step halves the range, so it needs O(log n) comparisons [2].\n\nA common mistake is computing `mid = (lo + hi) / 2`, which can overflow; use `lo + (hi - lo) / 2`.")];
}

// ---- running a journey as an SSE stream ------------------------------------------------------

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function streamSteps(res, t, steps) {
  res.writeHead(200, { ...cors(), "Content-Type": "text/event-stream", "Cache-Control": "no-cache", Connection: "keep-alive" });
  const send = (event, data) => res.write(`event: ${event}\ndata: ${JSON.stringify(data)}\n\n`);
  for (const step of steps) {
    await sleep(STEP_DELAY_MS);
    if (step.interrupt) {
      Object.assign(t, { pending: step.interrupt, continuation: step.resume });
      send("interrupt", step.interrupt);
      return res.end();
    }
    if (step.done !== undefined) {
      Object.assign(t, { pending: null, continuation: null });
      send("done", { answer: step.done, sources: t.route === "retrieve" ? SOURCES : [], summary: summary(t) });
      return res.end();
    }
    Object.assign(t, step.set);
    t.trace.push(step.trace);
    send("node", { node: step.node, trace: step.trace, summary: summary(t), update: step.set });
  }
  send("error", { message: "mock journey ended without done or interrupt", node: null });
  res.end();
}

// ---- HTTP ------------------------------------------------------------------------------------

function cors() {
  return { "Access-Control-Allow-Origin": "*", "Access-Control-Allow-Headers": "Content-Type", "Access-Control-Allow-Methods": "GET, POST, OPTIONS" };
}

function json(res, status, body) {
  res.writeHead(status, { ...cors(), "Content-Type": "application/json" });
  res.end(JSON.stringify(body));
}

async function readJson(req) {
  let raw = "";
  for await (const chunk of req) raw += chunk;
  try {
    return JSON.parse(raw || "{}");
  } catch {
    return null;
  }
}

const server = http.createServer(async (req, res) => {
  const url = new URL(req.url, `http://localhost:${PORT}`);
  const [, first, threadId, action] = url.pathname.split("/");
  if (req.method === "OPTIONS") return res.writeHead(204, cors()).end();
  if (req.method === "GET" && first === "health") return json(res, 200, { ok: true, index_loaded: false, fake_mode: true });
  if (first !== "threads") return json(res, 404, { detail: "Not found" });

  if (req.method === "POST" && !threadId) {
    const id = randomUUID();
    threads.set(id, newThread());
    return json(res, 200, { thread_id: id });
  }
  const t = threads.get(threadId);
  if (!t) return json(res, 404, { detail: "Unknown thread" });

  if (req.method === "GET" && action === "state") {
    const next = t.pending ? [{ clarification: "ask_user", solution_gate: "solution_gate", review: "review" }[t.pending.kind]] : [];
    return json(res, 200, { summary: summary(t), next, pending: t.pending, trace: t.trace });
  }
  if (req.method === "POST" && action === "messages") {
    const body = await readJson(req);
    const question = typeof body?.question === "string" ? body.question : "";
    if (!question || question.length > 8000) return json(res, 422, { detail: "question must be 1 to 8000 characters" });
    if (t.pending) return json(res, 409, { detail: "This conversation is paused; resume it first" });
    Object.assign(t, { trace: [], retry_count: 0, code_check: {}, low_confidence: false });
    return streamSteps(res, t, journey(t, question));
  }
  if (req.method === "POST" && action === "resume") {
    const body = await readJson(req);
    if (!body || typeof body.value !== "object" || body.value === null) return json(res, 422, { detail: "value must be an object" });
    if (!t.pending) return json(res, 409, { detail: "Nothing is waiting to be resumed" });
    const continuation = t.continuation;
    Object.assign(t, { pending: null, continuation: null });
    return streamSteps(res, t, continuation(body.value));
  }
  return json(res, 404, { detail: "Not found" });
});

server.listen(PORT, () => console.log(`Mock tutor API on http://localhost:${PORT} (review all answers: ${REVIEW_ALL})`));
