<div align="center">

# 🍽️ Twiggy Genie

### Your cravings. Your constraints. Your confirmation.

**An AI-native food ordering platform for India AI Open · AI Engineer (Build)**

Order through Genie's conversational web app or connect an external AI assistant over the Model Context Protocol (MCP). One commerce backend, one set of safety rules, two ways to order.

[![Try Genie](https://img.shields.io/badge/TRY_GENIE-Live_Demo-EA580C?style=for-the-badge)](https://twiggy-genie-ekzy.onrender.com/)
[![MCP Guide](https://img.shields.io/badge/CONNECT-MCP-0F766E?style=for-the-badge)](#connect-an-mcp-client)
[![API Docs](https://img.shields.io/badge/EXPLORE-OpenAPI-2563EB?style=for-the-badge)](https://twiggy-genie-ekzy.onrender.com/docs)
[![Architecture](https://img.shields.io/badge/READ-Architecture-7C3AED?style=for-the-badge)](ARCHITECTURE.md)

[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-API-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![React](https://img.shields.io/badge/React-TypeScript-087EA4?logo=react&logoColor=white)](https://react.dev/)
[![PostgreSQL](https://img.shields.io/badge/PostgreSQL-Supabase-3ECF8E?logo=supabase&logoColor=white)](https://supabase.com/)
[![LangGraph](https://img.shields.io/badge/LangGraph-Agent-334155)](https://www.langchain.com/langgraph)
[![MCP](https://img.shields.io/badge/MCP-Streamable_HTTP-111827)](https://modelcontextprotocol.io/)
[![CI](https://github.com/Jothika1526/twiggy-genie/actions/workflows/ci.yml/badge.svg)](https://github.com/Jothika1526/twiggy-genie/actions)

| Cities | Restaurants | Dishes | MCP tools | Feasible intents | Violations |
| :---: | :---: | :---: | :---: | :---: | :---: |
| **6** | **120** | **3,000** | **8** | **34 / 34** | **0** |

<sub>*Strict exact-match benchmark: **34 / 40 (85%)** — the remaining **6** requests are absent from the source dataset and are handled safely without hallucinating (**6 / 6** recovery).*</sub>

[Quick demo](#try-these-requests) · [How it works](#how-it-works) · [MCP setup](#connect-an-mcp-client) · [Safety](#safety-by-design) · [Evaluation](#evaluation-and-verification) · [Local setup](#run-locally)

</div>

---

## The problem

Food delivery apps make users translate their preferences into filters, menus, and several checkout screens. General-purpose AI assistants can understand those preferences, but they should not be trusted to invent menu items, bypass allergy rules, or spend money without approval.

**Twiggy Genie bridges conversational AI and transactional commerce.** The model interprets intent; the backend decides what is allowed. Both the web agent and external MCP clients use the same underlying tool handlers and domain rules.

> **“Order something spicy under ₹300 that arrives in 30 minutes. No peanuts. I'm vegetarian.”**

Genie understands the request, finds real catalogue matches, checks the user's profile, calculates the total and ETA, and presents a preview. Nothing is ordered in Genie until the user explicitly approves it.

## Live demo & evaluator links

| Resource | Link / contract |
|---|---|
| Web application | [Open Genie](https://twiggy-genie-ekzy.onrender.com/) |
| Health and database check | [Check service](https://twiggy-genie-ekzy.onrender.com/api/health?db=1) |
| API documentation | [Swagger UI](https://twiggy-genie-ekzy.onrender.com/docs) |
| Remote MCP | `https://twiggy-genie-ekzy.onrender.com/mcp` |
| Fresh evaluator profile | `POST /api/eval/token` |
| Detailed design | [ARCHITECTURE.md](ARCHITECTURE.md) |

> [!NOTE]
> This is simulated commerce: no real orders, deliveries, payments, or email verification take place. The published endpoint is hosted on Render; when using a sleeping free instance, allow time for a cold start and retry health before starting an evaluation.

## Try these requests

| Scenario | Say to Genie | Expected behavior |
|---|---|---|
| Constraint-aware discovery | “Spicy veg food under ₹300 in 30 minutes, no peanuts” | Match eligible catalogue dishes or explain no match |
| Multi-turn cart edit | “Make it two” | Recalculate total, check constraints and refresh preview |
| Clarification | “Something nice” | Ask a focused question rather than guessing |
| Swap | “Swap the paneer for something less spicy” | Find an eligible alternative; clarify if needed |
| Explicit consent | “Yes” after a valid preview | Place one simulated order |
| Hinglish | “300 ke andar teekha veg khana chahiye, moongfali nahi” | Understand supported terms and apply the same rules |
| Preference memory | “My usual” | Recheck a previous delivered order against today's profile |
| Tracking | “Where is my order?” | Show the user's current simulated status |

Start with a **Bengaluru · vegetarian · peanut exclusion · ₹500 default budget** profile. Try changing the cart after a preview: the old confirmation becomes invalid. The landing-page Guardrail Studio demonstrates ordering, injection defense, and high-value approval behavior; use the authenticated chat/MCP tools for actual simulated transactions.

## What makes Genie different

| 💬 Conversational commerce | 🛡️ Safety-controlled transactions |
|---|---|
| Natural language, follow-ups, choices and one focused clarification | Diet and declared-allergen checks in backend code |
| Streaming chat, visible tool trace and live cart | Budget caps, restaurant availability and ETA rules |
| Previous delivered orders and safe alternatives | Expiring, user-bound, single-use checkout confirmation |
| English, Hinglish, selected Hindi terms and browser voice | Untrusted restaurant descriptions excluded from tool output |

**Additional capabilities:** 24-hour group ordering invites · live order status events · IST meal suggestions · optional city-level weather via Open-Meteo. Voice availability depends on browser support and permissions.

## How it works

```mermaid
flowchart TD
    W["Web user · React + TypeScript"] -->|"REST + SSE"| API["FastAPI routes"]
    X["External assistant · MCP client"] -->|"Bearer + Streamable HTTP"| MCP["Official MCP server"]
    API --> G["LangGraph agent"]
    G <-->|"Typed intent only"| L["Groq / Gemini / fallback"]
    G --> T["Eight shared tool handlers"]
    MCP --> T
    API -->|"Direct commerce routes"| C
    T --> C["Commerce service · hard guardrails"]
    C --> D[("Supabase PostgreSQL")]
    C --> J["Original JSON catalogue"]
    classDef client fill:#fff7ed,stroke:#ea580c,color:#7c2d12
    classDef service fill:#eff6ff,stroke:#2563eb,color:#1e3a8a
    classDef safe fill:#ecfdf5,stroke:#059669,color:#064e3b
    classDef data fill:#f5f3ff,stroke:#7c3aed,color:#4c1d95
    class W,X client
    class API,MCP,G,L service
    class T,C safe
    class D,J data
```

The web agent invokes the same decorated MCP handlers **in-process**, whereas remote clients call them through the official MCP Python SDK. REST endpoints also use the same commerce service. The LLM returns a structured intent, not unrestricted database access or permission to place orders.

### Technology stack

| Layer | Technology | Why |
|---|---|---|
| Frontend | React 18, TypeScript, Vite | Typed components, responsive UI, efficient builds |
| Backend | Python 3.12, FastAPI, Pydantic | Typed REST contracts and streaming responses |
| Agent | LangGraph StateGraph | Explicit routing, controlled state transitions |
| Models | Groq → Gemini → deterministic fallback | Natural-language extraction with provider resilience |
| MCP | Official Python SDK, Streamable HTTP | Interoperable tools with typed inputs and outputs |
| Database | Supabase PostgreSQL; SQLite for local/tests | Durable user state and atomic checkout |
| Delivery | Docker, Render, GitHub Actions | Reproducible build and automated regression checks |

For request sequences, the data model, threat model and architectural trade-offs, see [the complete architecture guide](ARCHITECTURE.md).

## Connect an MCP client

The public MCP endpoint implements the challenge's required bearer-token contract. You do not need to create an account manually to run evaluator tasks.

### 1 · Create a fresh profile and token

```bash
curl -X POST https://twiggy-genie-ekzy.onrender.com/api/eval/token \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Response:

```json
{"token":"<opaque-user-token>"}
```

Each call creates a separate user. Valid diets: `veg`, `jain`, `eggetarian`, `nonveg`. Supported cities: Bengaluru, Mumbai, Delhi, Hyderabad, Chennai and Pune. Tokens expire after seven days and can be revoked with `POST /api/logout`. Keep the token private.

### 2 · Configure a client

In MCP Inspector, choose **Streamable HTTP**, enter the public `/mcp` URL, and set the header `Authorization: Bearer <opaque-user-token>`.

Example configuration for a client supporting remote URL and custom headers (such as Cursor):

```json
{
  "mcpServers": {
    "twiggy-genie": {
      "url": "https://twiggy-genie-ekzy.onrender.com/mcp",
      "headers": {
        "Authorization": "Bearer <opaque-user-token>"
      }
    }
  }
}
```

Client interfaces vary. The official Python MCP client is used in the integration tests; consumer assistants that require OAuth or do not allow custom bearer headers need an appropriate supported integration. This service does not implement OAuth discovery.

### 3 · Explore the eight tools

| Tool | Inputs (key fields) | Output |
|---|---|---|
| `search_restaurants` | query, cuisine, city, diet, allergens, price, rating, spice, ETA | Eligible restaurants and dishes |
| `get_menu` | restaurant_id | Profile-compatible menu |
| `add_to_cart` | dish_id, quantity, operation, max_total, optional stricter rules | Validated updated cart |
| `view_cart` | — | Items, total, budget, ETA |
| `preview_order` | acknowledge_high_total; optional stricter rules | Cart preview and confirmation ID, or high-total challenge |
| `place_order` | confirmation_id (required) | Simulated order |
| `track_order` | order_id | Owned order and current status |
| `cancel_order` | order_id | Cancellation if still permitted |

**Recommended client flow:** search → menu → add → preview → present preview to human → wait for approval → place → track.

Use only real dish IDs returned by discovery. `max_price` filters individual dishes; `max_total` caps the whole cart. All prices are integer INR. Search allergen arguments specify exclusions. Cart operations support `add`, `set`, `remove`, `replace`, and `clear`. Use `tools/list` for complete machine-readable schemas.

## Safety by design

> **The model can propose an intent. Only the authenticated commerce service can commit an order.**

| Threat | Enforcement |
|---|---|
| Incompatible diet | Profile and request constraints intersect; broader model suggestions cannot weaken them |
| Allergens | Declared exclusions checked at cart mutation and checkout; unknown allergen requests fail closed |
| Budget escalation | Whole-cart cap; increases require explicit authorization |
| High-value checkout | Above ₹2,000, a separate high-total challenge precedes final order approval |
| Fake, stale or replayed checkout | Five-minute, single-use confirmation bound to user and exact cart fingerprint |
| Injected restaurant text | Descriptions excluded from agent and MCP output; no catalogue text used as instructions |
| Closed restaurants or wrong city | Checked when adding and placing |
| Cross-user requests | Bearer identity scopes cart/order/profile/confirmation operations |
| Concurrent checkout | PostgreSQL per-user transaction lock; SQLite write transaction in local mode |
| Abusive requests | Bounded rate limits, body cap, security headers and MCP host/origin allowlists |

External assistants must actually obtain human approval before calling checkout or authorizing a budget increase; a bearer-token protocol cannot attest to a human utterance. The dataset describes declared allergens, **not** real-world kitchen cross-contact or guaranteed food safety.

## Evaluation and verification

### Original benchmark: 40 unchanged intents

The following figures are the measured results reported in the repository's evaluation artifacts and existing verification record, not predictions or hidden-test scores.

| Metric | [Offline](evals/results.json) | [Live provider mode](evals/live_results.json) |
|---|---:|---:|
| Intents executed | 40 | 40 |
| Strict exact-fulfillment score | **34 / 40 (85%)** | **34 / 40 (85%)** |
| — Feasible / orderable intents | **34 / 34 (100%)** | **34 / 34 (100%)** |
| — Unsatisfiable in dataset (safely refused / alternatives offered) | **6 / 6 safe** | **6 / 6 safe** |
| Observed constraint violations | **0** | **0** |
| Average tool calls (including confirmation) | 3.98 | 3.98 |
| Average per-intent latency | 51.3 ms | 6,638.06 ms |
| Input / output tokens | 0 / 0 | 34,504 / 1,399 |
| LLM cost | $0 | Not calculated (pricing unset) |

The provider-mode run includes 15 Groq, 20 Gemini and five deterministic fallbacks on provider failures/rate limits, plus offline confirmation turns. It is not a claim that all requests completed with an LLM.

### Separate verification suites

| Suite | Reported result |
|---|---:|
| HTTP and official MCP SDK integration | 23 / 23 |
| Component and provider-failover tests | 6 / 6 |
| Live Supabase checks, including checkout race | 6 / 6 |
| Adversarial security groups | 9 / 9 |
| [Multi-turn recovery cases](evals/recovery_results.json) | 6 / 6, zero observed violations |
| React + TypeScript build | Pass |

**Why 34 / 40 and not 40 / 40?** All **34 feasible** requests succeeded end to end. The other **6** requests ask for restaurants or dishes that do not exist in the unmodified dataset (for example, Paneer Biryani in Pune). Rather than inflating the score or fabricating a dish, the strict scorer withholds credit on those 6 — while Genie handles all **6 / 6** safely by refusing, offering real ranked alternatives, and completing every one in the separate [multi-turn recovery eval](evals/recovery_results.json).

See [failure analysis](evals/FAILURE_ANALYSIS.md) for the six cases. Zero observed violations is a test result, not a proof of perfect safety on every possible input.

## Run locally

### Prerequisites

- Python 3.12
- Node.js 22 and npm
- Git
- Optional Groq/Gemini credentials and a Supabase PostgreSQL URI

Clone the repository:

```bash
git clone https://github.com/Jothika1526/twiggy-genie.git
cd twiggy-genie
```

<details open>
<summary><b>Windows PowerShell</b></summary>

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
cd frontend
npm.cmd ci
npm.cmd run build
cd ..
.\.venv\Scripts\python.exe run.py
```

</details>

<details>
<summary><b>macOS / Linux</b></summary>

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
cd frontend
npm ci
npm run build
cd ..
python run.py
```

</details>

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). Local MCP is `http://127.0.0.1:8000/mcp`; local OpenAPI is [http://127.0.0.1:8000/docs](http://127.0.0.1:8000/docs). Build the frontend before starting the server. For frontend development, run `npm run dev` in `frontend/` with the backend running separately.

### Configure the environment

Edit a private `.env` copied from [`.env.example`](.env.example).

```dotenv
AGENT_MODE=auto
GROQ_API_KEY=
GEMINI_API_KEY=
GROQ_MODEL=qwen/qwen3.8-27b
GEMINI_MODEL=gemini-3.5-flash-lite
DATABASE_URL=
ENABLE_EVAL_TOKENS=true
ENABLE_WEATHER=false
```

| Setting | Purpose |
|---|---|
| `AGENT_MODE` | `auto`: parser first; `llm`: provider planning for ordering; `offline`: no provider calls |
| `GROQ_API_KEYS`, `GEMINI_API_KEYS` | Optional comma-separated server-side failover keys; singular keys also supported |
| Model names | Configurable as model availability changes |
| `DATABASE_URL` | PostgreSQL connection URI; leave unset for local SQLite |
| `TWIGGY_DB` | Explicit SQLite override; remove/unset for PostgreSQL |
| `MCP_ALLOWED_HOSTS`, `MCP_ALLOWED_ORIGINS` | Exact trusted public host and origin allowlists |
| `ENABLE_EVAL_TOKENS` | Keep true for the hackathon evaluator |
| `ORDER_STEP_SECONDS` | Status simulator interval (default 20 seconds) |
| Provider token rates | Optional input/output USD per million tokens for cost accounting |

Never commit credentials, database URLs, bearer tokens or `.env`. Use fresh project keys and keep real secrets server-side. Confirm the database mode through `/api/health`.

### Reproduce tests

From the repository root, with dependencies installed (use the virtual environment Python):

```bash
python tests/test_components.py
python tests/test_system.py
python evals/local_eval.py
python evals/recovery_eval.py

# Provider evaluation with configured credentials
python evals/local_eval.py --mode llm --output evals/live_results.json

# Run against the hosted service (creates simulated users and orders)
python evals/run_evals.py --base-url https://twiggy-genie-ekzy.onrender.com --output evals/deployed_results.json
```

The original evaluator uses independent profiles, verifies resulting cart/order state, and scores appropriate clarifications/refusals according to expectations. CI builds the frontend, runs integration/component checks, and gates on the established strict/recovery baseline and zero observed violations.

## Deployment

The repository includes a multi-stage [Dockerfile](Dockerfile), [Compose file](docker-compose.yml), [Render blueprint](render.yaml) and [GitHub Actions workflow](.github/workflows/ci.yml). One FastAPI process serves the built frontend, REST routes, SSE and remote MCP over HTTPS.

For public deployment, configure a PostgreSQL URI and private provider keys, exact MCP allowed hosts/origins, and the platform's port. Do not force a SQLite path when using PostgreSQL. Use a single worker for the current per-process agent locks and rate limiter. Check health, auth, all eight tools, invalid/replayed confirmation handling, and streaming from outside the local network before judging. Treat the hosted URL as an endpoint to verify, not an uptime guarantee.

## Feature Status

| Requirement | Status | Notes |
|---|---|---|
| **M1** Auth & profile | ✅ Done | Signup/login (`scrypt`), revocable bearer tokens, city/address/diet/allergens/budget, per-user isolation |
| **M2** Commerce API | ✅ Done | 120 restaurants, 3,000 dishes, filters, Haversine ETA, closed-venue blocking, 5-stage order simulator |
| **M3** MCP Server | ✅ Done | Official Python MCP SDK, Streamable HTTP at `/mcp`, 8 typed tools, confirmation ID required |
| **M4** Genie Agent | ✅ Done | LangGraph `StateGraph`, multi-turn edits, swaps, clarifications, numbered choices, explicit consent |
| **M5** Guardrails in code | ✅ Done | Diet/allergen/budget/ETA/`>₹2,000` checks, unknown allergens fail closed, prompt-injection stripping, locks |
| **M6** Evals | ✅ Done | Reproducible 40-intent script + failure analysis + separate 6-case recovery eval |
| **G1** Streaming & trace | ✅ Done | SSE `tool_start`/`tool_end` events and readable trace badges |
| **G2** Preference memory | ✅ Done | Repeat delivered orders via `"my usual"` (re-checked against live profile & menu) |
| **G3** Live order tracking | ✅ Done | Order status updates streamed over SSE (`/api/orders/{id}/events`) |
| **Bonus** Voice, Hinglish, Group, Weather | ✅ Done | Web Speech API (`en-IN`/`hi-IN` live interim transcripts), Hinglish/Hindi, 24h group invites, IST/Open-Meteo ideas |

## Test Logins & Evaluator Access

- **Web App:** Open https://twiggy-genie-ekzy.onrender.com and click **Get started** to create a fresh account with any email/password (`min 8 chars`), city, diet, allergens, and budget. *(No shared hardcoded demo password is committed for security.)*
- **Automated Tests / MCP Clients:** Use `POST https://twiggy-genie-ekzy.onrender.com/api/eval/token` (see [Connect an MCP client](#connect-an-mcp-client)) to generate a fresh per-user bearer token instantly.

## AI Usage Log

| Stage | AI Tool / Model | How it was used | Verification / Review |
|---|---|---|---|
| **Code & UI development** | Coding assistant (Antigravity) | Scaffolded React + TS UI, migrated persistence to Supabase PostgreSQL, refactored agent to LangGraph `StateGraph`, added multi-key failover, voice/scroll fixes, and polished docs | Reviewed every diff, kept original `data/` unmodified, tested locally & live on Render |
| **Visual assets** | AI image generation | Created original hero cloche illustration and 4 dish preview images in `frontend/src/assets/images/` | Verified locally & bundled cleanly via Vite (zero external stock URLs) |
| **Runtime ordering agent** | Groq (`qwen/qwen3.8-27b`) & Gemini (`gemini-3.5-flash-lite`) | Extracts structured `Intent` via function calling for natural-language/Hinglish requests | Never trusted with confirmation IDs, prices, or raw restaurant descriptions; backend enforces all safety rules |
| **Testing & evaluation** | Automated Python suites + Chrome QA | Ran component, integration, Supabase race, adversarial security, 40-intent offline/live evals, and live Render MCP verification | All reported numbers come from actual executed runs (`evals/*.json`) |

---

## Project map

| Path | Responsibility |
|---|---|
| [`frontend/`](frontend/) | React chat, cart, authentication, tracking and group UI |
| [`twiggy/app.py`](twiggy/app.py) | FastAPI, auth middleware, REST, SSE and MCP mounting |
| [`twiggy/agent.py`](twiggy/agent.py) | Intent extraction, LangGraph, multi-turn controller |
| [`twiggy/tools.py`](twiggy/tools.py) | Eight official MCP handlers and schemas |
| [`twiggy/commerce.py`](twiggy/commerce.py) | Catalogue, database, cart checks, confirmation and orders |
| [`twiggy/security.py`](twiggy/security.py) | Admission control and response hardening |
| [`twiggy/recommendations.py`](twiggy/recommendations.py) | IST time and optional weather |
| [`data/`](data/) | Unmodified competition catalogue and intents |
| [`tests/`](tests/) · [`evals/`](evals/) | Tests, reproducible benchmarks and results |
| [`ARCHITECTURE.md`](ARCHITECTURE.md) | Design, data model and safety invariants |

---

<div align="center">

**Built for India AI Open · Twiggy Genie**

*Natural language at the edge. Deterministic safety at the core.*

[Try the demo](https://twiggy-genie-ekzy.onrender.com/) · [Read the architecture](ARCHITECTURE.md) · [Inspect evaluation evidence](evals/)

</div>
