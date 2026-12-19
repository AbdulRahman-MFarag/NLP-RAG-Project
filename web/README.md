# Web app (stage 7.2)

Next.js front end for the tutor: chat on the left, the live graph trace on the right, and the
pause panels (stage 7.3) under the chat. It talks to the FastAPI server from stage 7.1 over the
API in `docs/CONTRACT.md` §10; the TypeScript types are in `lib/types.ts` (§11).

## Run it

```bash
cd web
cp .env.example .env.local      # PowerShell: Copy-Item .env.example .env.local
npm install
npm run dev                     # http://localhost:3000
```

The page expects the API at `NEXT_PUBLIC_API_URL` (default `http://localhost:8000`): start the
real server with `agentic-rag-api` once stage 7.1 lands.

Until then, run the mock API in a second terminal: `npm run mock`. It follows CONTRACT.md §10
(same endpoints, status codes and SSE events) and picks a journey from the question: "hi" (chat),
"python" (out of scope), "my code doesn't work" (clarify pause), "give me the full solution"
(solution gate, then TA review), "hint" (the hint ladder), anything else (explain).
`MOCK_REVIEW_ALL=true npm run mock` sends every answer to TA review.

## Where things are

| File | What |
|---|---|
| `lib/types.ts` | TypeScript mirror of CONTRACT.md §11 |
| `lib/sse.ts`, `lib/api.ts` | SSE over POST, and the four API calls |
| `hooks/useTutor.ts` | all page state and the `ask` / `resume` / `newProblem` actions |
| `components/Chat.tsx`, `components/TracePanel.tsx` | chat with highlighted C++ and `[n]` citations; badges and the live trace |
| `app/page.tsx` | layout, Student / TA toggle, and the slots for the 7.3 pause panels |
| `mock/server.mjs` | the mock API |

## Checks (also run in CI)

```bash
npm run lint
npm run build
```
