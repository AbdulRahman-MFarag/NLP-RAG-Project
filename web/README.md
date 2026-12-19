# Web app (stage 7.2)

Next.js front end for the tutor: chat on the left, the live graph trace on the right, and the
pause panels (stage 7.3) under the chat. It talks to the FastAPI server from stage 7.1 over the
API in `docs/CONTRACT.md` §10; the TypeScript types are in `lib/types.ts` (§11).

## Run it

Two terminals, both from the repository root.

1. **The API** (stage 7.1):

   ```bash
   pip install -e .                 # once, and again after pyproject.toml changes
   agentic-rag-api                  # http://localhost:8000, real models (needs LLM_API_KEY and the index)
   ```

   No API key or index? Start it in fake mode instead: scripted answers, same API.
   `FAKE_MODE=true agentic-rag-api` (PowerShell: `$env:FAKE_MODE="true"; agentic-rag-api`).

2. **The web app**:

   ```bash
   cd web
   cp .env.example .env.local       # PowerShell: Copy-Item .env.example .env.local
   npm install
   npm run dev                      # http://localhost:3000
   ```

`NEXT_PUBLIC_API_URL` in `.env.local` must point at the API (default `http://localhost:8000`). If
port 8000 is taken, run the API with `python -m uvicorn agentic_rag.api.server:app --port 8010`
and set `NEXT_PUBLIC_API_URL=http://localhost:8010`.

With `REVIEW_ALL_ANSWERS=true` (the default) every answer waits for a TA review; until the 7.3
review panel lands, set `REVIEW_ALL_ANSWERS=false` in the repository's `.env` to see hints and
explanations reach the student directly (full solutions and debug answers are always reviewed).

## Checks (also run in CI)

```bash
npm run lint
npm run build
```

## Where things are

| File | What |
|---|---|
| `lib/types.ts` | TypeScript mirror of CONTRACT.md §11 |
| `lib/sse.ts`, `lib/api.ts` | SSE over POST, and the four API calls |
| `lib/motion.ts` | shared GSAP motion (nothing moves under prefers-reduced-motion) |
| `hooks/useTutor.ts` | all page state and the `ask` / `resume` / `newProblem` actions |
| `components/Chat.tsx`, `components/TracePanel.tsx` | chat with highlighted C++ and `[n]` citations; badges and the live trace |
| `app/page.tsx` | layout, Student / TA toggle, and the slots for the 7.3 pause panels |
