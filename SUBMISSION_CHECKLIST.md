# Final submission checklist

## Included and tested locally

- [x] Original dataset unchanged; 120 restaurants, 3,000 dishes, 40 source intents.
- [x] Full **React + TypeScript (Vite)** + **FastAPI** + **PostgreSQL (Supabase)** (SQLite fallback) + **LangGraph (`StateGraph`)** + **Official MCP Python SDK** (`/mcp`) stack with bearer authentication and eight typed MCP tools.
- [x] Web chat with tool trace, cart, confirmation, alternative cards, group sharing, voice integration and time/weather suggestions.
- [x] Server-side allergen/diet/city/availability/budget/ETA restrictions, unknown allergen fail-closed behavior, confirmation expiry/replay/concurrency guardrails.
- [x] 23 integration cases, 6 live Supabase PostgreSQL checks, 5 component cases (incl. LangGraph `StateGraph`), and 9 adversarial security groups passing.
- [x] Original 40-intent offline results (`results.json`), live Groq/Gemini results (`live_results.json`), and independent six-case recovery report (`recovery_results.json`); zero observed violations in all runs.
- [x] Verified live Groq (`qwen/qwen3.8-27b`), live Gemini (`gemini-3.5-flash-lite`), Groq→Gemini fallback, live Open-Meteo weather, and Chrome browser QA flows (desktop & mobile).
- [x] Multi-stage Dockerfile (React + TS build + Python 3.12 runtime), Compose, environment template, Windows setup launcher, CI workflow (incl. frontend build), documentation and walkthrough.
- [x] No real API keys or local runtime database in distribution.

## Account-dependent release tasks

- [ ] Rotate the API keys and DB password shared in chat before public deployment; put newly scoped secrets only in local `.env` or host secret dashboard.
- [ ] Push remaining commits (3–7) to https://github.com/Jothika1526/twiggy-genie once approved (confirm `.env`, `.venv/`, `frontend/node_modules/`, `runtime/`, and `*.zip` are ignored).
- [ ] Check GitHub Actions passes; CI workflow is included and passes locally, awaiting GitHub push.
- [ ] Deploy to a public HTTPS host with a persistent disk, one worker, trusted host/origin configuration and secret environment settings; see `DEPLOYMENT.md`.
- [ ] Ensure public `POST /api/eval/token` returns a fresh usable bearer token and `/mcp` works via a real remote client. Run `python evals/run_evals.py --base-url https://YOUR-HOST` against the public endpoint.
- [ ] Write the real frontend and MCP URLs in README, plus any updated hosted evaluation evidence. Confirm a logged-out user can view the GitHub repo.
- [ ] Rehearse `DEMO_WALKTHROUGH.md` and submit the public repo and live links as required by the brief.

**Do not submit a local-only URL as a public deployment.** The source package is the locally tested implementation; account-specific publication and hosted verification remain required. Never describe supplemental recovery as 100% on the original 40 intents or claim hidden-test results.
