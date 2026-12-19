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

## Checks (also run in CI)

```bash
npm run lint
npm run build
```
