# PromptGate frontend

React + Vite + TypeScript + Tailwind CSS v4 + shadcn/ui (dark theme).
Setup, start, demo mode and tests are described in the [root README](../README.md).

```powershell
npm run dev     # http://localhost:5173 (also on your LAN IP, for a phone)
npm run build   # type-check + production build
npm run lint
```

The API base URL defaults to port 8000 on the same host that served the page; override it with
`VITE_API_URL` in `frontend/.env.local` if needed.
