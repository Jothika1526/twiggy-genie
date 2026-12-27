<div align="center">

# Twiggy Genie

**Order food from any AI assistant over MCP — safely, every time.**

A full-stack AI food-ordering platform built for India AI Open across **6 Indian cities** (`120` restaurants · `3,000` dishes · `40` evaluation intents).

[![Live App](https://img.shields.io/badge/Live%20App-Render-0f5132?style=for-the-badge)](https://twiggy-genie-ekzy.onrender.com)
[![MCP Endpoint](https://img.shields.io/badge/MCP-Streamable%20HTTP-d95d24?style=for-the-badge)](https://twiggy-genie-ekzy.onrender.com/mcp)
[![API Docs](https://img.shields.io/badge/API%20Docs-Swagger-166a42?style=for-the-badge)](https://twiggy-genie-ekzy.onrender.com/docs)
[![Eval Score](https://img.shields.io/badge/Evals-34%2F40%20%7C%200%20Violations-0b3a24?style=for-the-badge)](evals/results.json)

</div>

---

## Live Links

| Resource | URL |
|---|---|
| **Web App (Genie Chat UI)** | https://twiggy-genie-ekzy.onrender.com |
| **Remote MCP Endpoint** | `https://twiggy-genie-ekzy.onrender.com/mcp` |
| **Swagger / OpenAPI Docs** | https://twiggy-genie-ekzy.onrender.com/docs |
| **Health Check (with DB ping)** | https://twiggy-genie-ekzy.onrender.com/api/health?db=1 |
| **Test Token Endpoint** | `POST https://twiggy-genie-ekzy.onrender.com/api/eval/token` |

> All orders and deliveries are **simulated** for demo purposes — no real payments or emails are triggered.

---

## Architecture

```mermaid
flowchart LR
    U["Web User (React + TS)"] -->|SSE Chat & REST| API["FastAPI Backend"]
    EXT["External AI Client<br/>(Cursor / Claude / Inspector)"] -->|Bearer Token · Streamable HTTP| MCP["Official MCP Server (/mcp)"]
    API --> AGENT["LangGraph StateGraph<br/>(Groq → Gemini Failover)"]
    AGENT --> TOOLS["8 Typed MCP Tool Handlers"]
    MCP --> TOOLS
    TOOLS --> GUARD["Transactional Guardrails<br/>(Diet · Allergens · Budget · Confirm ID)"]
    GUARD --> DB["Supabase PostgreSQL<br/>(SQLite fallback for tests)"]
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for full design details and safety invariants.

---

## Tech Stack

| Layer | Technology |
|---|---|
| **Frontend** | React 18, TypeScript, Vite (SSE streaming, Web Speech API, responsive UI) |
| **Backend** | Python 3.12, FastAPI, Pydantic |
| **Database** | PostgreSQL on Supabase (`psycopg` pool + `pg_advisory_xact_lock`), SQLite fallback |
| **MCP Server** | Official Python MCP SDK (Streamable HTTP, 8 typed tools, DNS-rebinding protection) |
| **Agent** | LangGraph `StateGraph` (`parse_intent` → `order_action` / `execute_tools`) |
| **LLMs** | Groq (`qwen/qwen3.8-27b`) → Gemini (`gemini-3.5-flash-lite`) multi-key failover + deterministic fallback |
| **Deploy & CI** | Multi-stage Docker, Render (`render.yaml`), GitHub Actions CI |

---

## Connect Any MCP Client (2 Steps)

### 1. Generate a per-user bearer token (required eval contract)

```bash
curl -X POST https://twiggy-genie-ekzy.onrender.com/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Returns `{"token": "<opaque-bearer-token>"}` scoped to a fresh user (7-day expiry, revocable via `POST /api/logout`).

### 2. Configure Cursor, Claude Desktop, or MCP Inspector

Use **Streamable HTTP** transport:

```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "https://twiggy-genie-ekzy.onrender.com/mcp",
      "headers": {
        "Authorization": "Bearer <TOKEN_FROM_EVAL_ENDPOINT>"
      }
    }
  }
}
```

### The 8 Typed MCP Tools

| Tool | Purpose |
|---|---|
| `search_restaurants` | Filter 120 venues by city, cuisine, diet, allergen exclusions, price, rating, spice & ETA |
| `get_menu` | Load profile-compatible dishes (restaurant descriptions deliberately excluded) |
| `add_to_cart` | Transactional `add` / `set` / `remove` / `replace` / `clear` with hard guardrails |
| `view_cart` | Return user-scoped cart, subtotal, budget cap & travel ETA |
| `preview_order` | Issue a single-use, 5-minute confirmation ID (or challenge if total > ₹2,000) |
| `place_order` | Atomically validate confirmation ID, cart fingerprint & constraints before placing |
| `track_order` | Track `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` |
| `cancel_order` | Cancel active orders up through `ACCEPTED` |

---

## Safety Guardrails (Enforced in Code)

- **Hard diet & allergen checks** — blocks violations server-side across profile and session restrictions; aliases normalized (`moongfali` → `peanut`, `lactose` → `dairy`, `prawns` → `shellfish`); unknown allergens (e.g., `sesame`) **fail closed**.
- **Confirmation ID protocol** — `place_order` requires a valid, unexpired, single-use, user-bound, cart-fingerprinted ID from `preview_order`. Any cart/profile edit invalidates it immediately.
- **High-value double check** — orders above **₹2,000** require a separate challenge + explicit approval step.
- **Prompt-injection defense** — untrusted restaurant descriptions are stripped before reaching the LLM or MCP responses.
- **Concurrency & isolation** — per-user `pg_advisory_xact_lock` (SQLite `BEGIN IMMEDIATE`) prevents duplicate checkout; every query is scoped by authenticated `uid`.
- **Ingress hardening** — per-IP & per-token rate limits, 128 KiB body cap, `no-store` API cache headers, `X-Frame-Options: DENY`, `nosniff`, and strict `MCP_ALLOWED_HOSTS` / `MCP_ALLOWED_ORIGINS`.

---

## Features & Bonus Capabilities

- **Multi-turn Genie chat** — quantity updates (`"make it two"`), swaps, removals, cheaper options, clarifying questions, numbered option cards, and explicit order confirmation.
- **Streaming & live tracking** — SSE tool-call traces (`→` / `✓` / `!`) and live 5-stage order updates pushed to the sidebar.
- **Preference memory** — repeat past delivered orders via `"my usual"` (re-checked against current menu & safety profile).
- **Voice & Hinglish** — browser speech recognition (`en-IN` / `hi-IN`), read-aloud synthesis, plus native English, Hinglish (`"300 ke andar teekha veg khana chahiye, moongfali nahi"`), and selected Hindi support.
- **Group ordering** — shareable 24-hour invite links where same-city friends add dishes that pass **both** profiles; only the host approves checkout.
- **Time-of-day & optional weather ideas** — IST meal suggestions plus optional Open-Meteo city-center weather (`ENABLE_WEATHER=true`) with honest offline fallback.
- **Interactive Guardrail Studio** — landing page simulator showing live Hinglish ordering, prompt-injection defense, and `> ₹2,000` approval locks.

---

## Verification & Evaluation Results

All numbers below are **actual measured runs** against the unmodified hackathon dataset (`120` restaurants, `3,000` dishes, `40` intents).

| Metric | Offline ([`results.json`](evals/results.json)) | Live LLM ([`live_results.json`](evals/live_results.json)) |
|---|---:|---:|
| **Original intents run** | 40 | 40 |
| **Task success** | **34 / 40 (85.0%)** | **34 / 40 (85.0%)** |
| **Constraint violations** | **0** | **0** |
| **Avg tool calls (incl. confirm)** | 3.98 | 3.98 |
| **Avg per-intent latency** | 51.3 ms | 6,638.06 ms |
| **Tokens (in / out)** | 0 / 0 | 34,504 / 1,399 |
| **Providers used** | `offline` | `groq` (15), `gemini` (20), `offline_fallback` (5), `offline` (17 confirms) |
| **Estimated cost** | $0.00 | `null` *(pricing unset)* |

> The 6 original misses involve unavailable restaurants, dishes, or unfeasible constraint combinations in the source dataset — never fabricated. A separate [recovery evaluation](evals/recovery_results.json) passes **6 / 6** with **0 violations** after multi-turn alternative selection (tracked separately from the 34/40 score). See [evals/FAILURE_ANALYSIS.md](evals/FAILURE_ANALYSIS.md).

### Test Suites

| Suite | Result |
|---|---|
| Integration & MCP SDK tests (`tests/test_system.py`) | **23 / 23 PASS** |
| Component & failover tests (`tests/test_components.py`) | **6 / 6 PASS** |
| Live Supabase PostgreSQL checks (incl. 8-way checkout race) | **6 / 6 PASS** |
| Adversarial security suite | **9 / 9 PASS** |
| Live Render deployment + 8 MCP tools + fake/replay blocks | **PASS** |
| Frontend build (`tsc --noEmit && vite build`) | **PASS** |

---

## Run Locally (Windows PowerShell)

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env   # add your own API keys & optional DATABASE_URL

# Build the React + TypeScript frontend
cd frontend
npm.cmd install
npm.cmd run build
cd ..

# Start backend + MCP server + web UI on http://127.0.0.1:8000
.\.venv\Scripts\python.exe run.py
```

Or double-click `start_windows.bat`. Run all tests and evaluations with:

```powershell
.\.venv\Scripts\python.exe tests/test_components.py
.\.venv\Scripts\python.exe tests/test_system.py
.\.venv\Scripts\python.exe evals/local_eval.py
.\.venv\Scripts\python.exe evals/recovery_eval.py
```

### Environment Variables

See [.env.example](.env.example) for the complete list. Key settings:

- `DATABASE_URL` — PostgreSQL URI (e.g. Supabase Session pooler); uses local SQLite automatically if unset.
- `GROQ_API_KEYS` / `GROQ_API_KEY` & `GEMINI_API_KEYS` / `GEMINI_API_KEY` — optional comma-separated failover keys.
- `AGENT_MODE` — `auto` (default), `llm`, or `offline`.
- `ENABLE_EVAL_TOKENS` — `true` (required for `/api/eval/token`).
- `ENABLE_WEATHER` — `false` (set `true` for live Open-Meteo city-center estimates).
- `MCP_ALLOWED_HOSTS` / `MCP_ALLOWED_ORIGINS` — exact public hostnames for `/mcp` DNS-rebinding protection.

---

## Repository Structure

```text
twiggy_genie/
├── twiggy/
│   ├── commerce.py          # DB layer (Postgres/SQLite), guardrails, cart, orders, groups
│   ├── tools.py             # Official MCP SDK server & 8 typed tool schemas
│   ├── agent.py             # LangGraph StateGraph agent & multi-key LLM failover
│   ├── app.py               # FastAPI routes, auth, SSE streaming, MCP mount
│   ├── security.py          # Rate limiter, body-size cap & security headers
│   └── recommendations.py   # Time-of-day & optional Open-Meteo weather ideas
├── frontend/                # React 18 + TypeScript + Vite web app
├── data/                    # Original 120 restaurants, 3,000 dishes, 40 intents
├── tests/                   # Component & HTTP/MCP integration suites
├── evals/                   # Reproducible eval runners, results & failure analysis
├── .github/workflows/ci.yml # Automated build, test & safety CI gate
├── Dockerfile               # Multi-stage Node + Python 3.12 container
├── render.yaml              # Render deployment Blueprint
└── ARCHITECTURE.md          # Detailed system design & safety invariants
```
