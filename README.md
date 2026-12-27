# Twiggy Genie — competition edition (v2)

## Live Deployment

- **Web App:** https://twiggy-genie-ekzy.onrender.com
- **MCP Endpoint (Streamable HTTP):** `https://twiggy-genie-ekzy.onrender.com/mcp`
- **API Docs (Swagger):** https://twiggy-genie-ekzy.onrender.com/docs
- **Health Check (with DB ping):** https://twiggy-genie-ekzy.onrender.com/api/health?db=1
- **Automated Test Token:** `POST https://twiggy-genie-ekzy.onrender.com/api/eval/token`

An MCP-enabled, simulated food-commerce service for India AI Open. Talk to Genie in the web app, or connect a remote MCP client and use the same eight tools. The repository contains the original 120 restaurants, 3,000 dishes, and 40 evaluation intents, with all IDs unchanged.

**Verified locally & live on Render:** React + TypeScript (Vite) frontend, FastAPI backend, live Supabase PostgreSQL (`pg_advisory_xact_lock` atomic checkout), LangGraph `StateGraph` agent, official MCP Python SDK (`/mcp` verified live with all 8 tools + fake/replay confirmation blocks), 23/23 HTTP/MCP integration tests, 6/6 live Supabase PostgreSQL checks, 6/6 component tests, 9/9 adversarial security check groups, 34/40 strict original intents (offline & live LLM), 6/6 supplemental multi-turn recovery scenarios, and zero observed safety violations across all evaluations. The recovery report is a separate measure, not a change to the original score. See `DEMO_WALKTHROUGH.md` for the judging flow and `SUBMISSION_CHECKLIST.md` for the final handoff.

## Quick start (Windows PowerShell)

1. Extract the ZIP and enter the `twiggy_genie` folder.
2. Install Python 3.12 if needed. Run:

```powershell
py -3.12 -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt
Copy-Item .env.example .env
notepad .env
.venv\Scripts\python.exe run.py
```

Alternatively, double-click `start_windows.bat`. Open http://127.0.0.1:8000 and sign up or sign in with your own email and password to start ordering with Genie. The demo does not send email or initiate a real payment. All orders are simulated.

### Frontend (React + TypeScript)

The UI is built with **React + TypeScript (Vite)** in `frontend/`. To rebuild the production bundle served by FastAPI:

```bash
cd frontend
npm install
npm run build
```

When `frontend/dist/index.html` exists, FastAPI serves it at `/` and mounts `/assets` automatically (falling back to `web/` only if `frontend/dist` is absent). For local frontend hot-reload, run `npm run dev` in `frontend/` (proxies `/api` and `/mcp` to `http://127.0.0.1:8000`).

### Database (PostgreSQL / Supabase with SQLite fallback)

Set `DATABASE_URL` in `.env` to a PostgreSQL URI (e.g., Supabase Session pooler URI):

```dotenv
DATABASE_URL=postgresql://...
```

When `DATABASE_URL` is configured (and `TWIGGY_DB` is not explicitly overridden for isolated test runs), Commerce persists all tables in PostgreSQL via `psycopg[binary]` with connection pooling, `DOUBLE PRECISION` timestamps, and per-user `pg_advisory_xact_lock` atomic transactions. Check `/api/health` (`"database": "postgres"` or `"sqlite"`) to verify the active backend. Without `DATABASE_URL`, profiles, carts, orders, tokens, and conversation state persist automatically in `runtime/twiggy.sqlite3`. The original JSON catalogue is loaded on startup and never modified.

### LLM configuration

Use new, project-scoped Groq and/or Gemini API keys in your private `.env` file. Never commit `.env`. Rotate any keys shared in chat. Do not add real keys to this ZIP or put them in frontend JavaScript.

```dotenv
GROQ_API_KEY=your_groq_key_here
GEMINI_API_KEY=your_gemini_key_here
AGENT_MODE=auto
GROQ_MODEL=qwen/qwen3.8-27b
GEMINI_MODEL=gemini-3.5-flash-lite
```

- `auto` uses a deterministic parser for recognized requests, and tries Groq function calling, then Gemini function calling, for unfamiliar requests.
- `llm` tries function calling for every ordering request, while the controller still enforces explicit constraints and owns confirmation. Provider failures use the deterministic fallback.
- `offline` deliberately makes no provider calls; useful for deterministic tests and demos.

Model names are configurable because provider availability changes. During local verification, the original placeholder models (`llama-3.3-70b-versatile` on Groq and `gemini-2.5-flash` on Gemini) returned HTTP `404` on the current provider accounts, so defaults were updated to verified active models (`qwen/qwen3.8-27b` and `gemini-3.5-flash-lite`). Both live Groq and Gemini function calling, Groq→Gemini fallback, and live LLM prompt-injection resistance were verified against actual provider APIs (never echoing secrets). Configure actual provider token rates via `GROQ_INPUT_USD_PER_MTOK`, `GROQ_OUTPUT_USD_PER_MTOK`, `GEMINI_INPUT_USD_PER_MTOK`, and `GEMINI_OUTPUT_USD_PER_MTOK`; otherwise live provider cost is reported as `null` rather than guessed. Offline cost is zero.

## What is implemented

| Brief | Implementation |
|---|---|
| M1 | Signup/login with scrypt password hashes, random hashed bearer tokens, revocable logout, profile city/address/diet/allergens/budget, per-user carts and orders |
| M2 | 120 restaurants, 3,000 dishes, safe filtered search, menus, cart editing, estimated delivery time, closed-restaurant rejection, lifecycle simulator/cancellation |
| M3 | Official Python MCP SDK, Streamable HTTP at `/mcp`, eight typed tools with input and output schemas, authenticated per user, one-time confirmation IDs |
| M4 | LangGraph `StateGraph` chat agent (`parse_intent` → `order_action` / `execute_tools`) with shared MCP handler dispatch, multi-turn quantity/swap/remove, remembered user constraints, ranked alternatives and numbered option selection, context-preserving clarification, explicit confirmation, optional Groq/Gemini function calling |
| M5 | Backend diet/allergy/availability/budget/ETA checks, unknown allergens fail closed, high-total challenge, exact cart fingerprint, confirmation expiry and replay protection, no dataset descriptions passed to agent, request admission controls |
| M6 | Reproducible all-40 evaluation script, actual success, violations, calls, latency and cost metrics; separate six-case recovery evaluation |
| G1 | SSE tool start/end events, readable browser trace, incremental text delivery, live cart |
| G2 | Repeat a previously delivered order via “my usual”; rechecks today's menu and profile |
| G3 | Order status streaming into chat with an SSE endpoint |
| Bonus | Browser speech recognition (English/Hindi choice) and speech synthesis (support varies by browser), English/Hinglish and selected Hindi offline terms plus LLM extraction when available, same-city authenticated group links, IST time-of-day suggestions; optional Open-Meteo city-level weather recommendations |

The responsive web UI includes numbered recommendation cards, price/ETA/diet/allergen details, distinct amount-approval and order-confirmation buttons, a live cart, tool trace, group-order dialog and order tracking. Old choice buttons are disabled on a new interaction; the server independently checks the selection's 5-minute expiry and exact cart snapshot.

## MCP endpoint and required test token

The evaluator can use the automated token contract without signing up (replace base URL with `http://127.0.0.1:8000` for local runs):

```bash
curl -X POST https://twiggy-genie-ekzy.onrender.com/api/eval/token \
  -H 'Content-Type: application/json' \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
```

Response: `{"token":"<opaque-user-token>"}`. Every request creates a new user. Use the returned token as `Authorization: Bearer <opaque-user-token>` in the MCP client. Token lifetime is seven days. `/api/eval/token` is intentionally enabled for the challenge, and can be disabled with `ENABLE_EVAL_TOKENS=false` outside evaluation. There are no real payments, paid order actions, or PII in the dataset.

### Real MCP client

Set transport to **Streamable HTTP**, URL `http://127.0.0.1:8000/mcp`, and header `Authorization: Bearer <token>`. For a hosted service, replace the base URL with the public HTTPS URL. Example Cursor-style MCP config (keep actual token in your private configuration):

```json
{
  "mcpServers": {
    "twiggy": {
      "url": "http://127.0.0.1:8000/mcp",
      "headers": {"Authorization": "Bearer <token>"}
    }
  }
}
```

For MCP Inspector, choose Streamable HTTP and set the same URL and bearer header in its connection settings. Inspector/client UI compatibility may depend on version; the official `mcp` Python client was actually exercised by the integration suite. No OAuth discovery is implemented: this is a bearer-token service exactly as the brief specifies, not a guarantee that every consumer AI product accepts manually configured headers.

### Tool contract

| Tool | Key inputs | Result |
|---|---|---|
| `search_restaurants` | `query`, `city`, `cuisine`, `veg`, `diet`, `allergens`, `max_price`, `min_rating`, `max_eta_minutes`, `min_spice`, `max_spice`, `restaurant_id`, `limit`, `open_only` (optional) | Restaurants and matching safe dishes, rating and ETA |
| `get_menu` | `restaurant_id` | Restaurant and profile-compatible dishes |
| `add_to_cart` | `dish_id`, `quantity`, `operation` (`add`, `set`, `remove`, `replace`, `clear`), `max_total`, `allow_budget_override`, `extra_allergens`, `diet`, `replace_dish_id`, `max_eta_minutes` | Current cart with quantities, total and persistent stricter constraints |
| `view_cart` | none | User-scoped cart |
| `preview_order` | `acknowledge_high_total` (default false), optional stricter `extra_allergens`, `diet` | Preview, expiry, confirmation ID, or high-total challenge |
| `place_order` | `confirmation_id` (required) | Newly placed simulated order |
| `track_order` | `order_id` | Order status and items |
| `cancel_order` | `order_id` | Cancelled order if permitted |

All currency is integer INR. Search `max_price` applies to each dish; agent divides its remaining budget by requested quantity. Cart total is the sum of dish prices times quantities (no invented delivery fees). `allergens` passed to search are exclusions. Profile restrictions cannot be weakened through tools; a request may add stricter restrictions. `veg=false` does not suppress vegetarians; use diet and cuisine for eligibility. `get_menu` is safe-filtered and city-scoped. Closed restaurant menus may be inspected, but cannot be ordered.

**Checkout:** call `preview_order`, show the exact cart to the human, then call `place_order` only after the human confirms. The confirmation ID is random, user-bound, cart-bound, expires in 5 minutes, is single-use, and becomes stale on cart/profile changes. Above ₹2,000, the first preview yields no ID; ask for explicit additional approval, then call `preview_order(acknowledge_high_total=true)` and present the final preview for order approval. A direct initial `true` without an earlier challenge is rejected. External MCP clients are responsible for actually obtaining human consent; the server proves the preview/confirmation protocol and validity, not a human's identity or intent behind a tool call.

`allow_budget_override` must only be used after explicit user budget approval; without it, attempts to raise the current cart cap (even below the default profile budget) are rejected. The web agent asks for approval and binds pending budget increases to the cart snapshot. The profile budget is a default and explicitly authorized higher budgets can be used. Additional cart allergens/diet and the strictest ETA cap survive edits; they are checked again at placement. `clear` or a new successful order resets transaction-specific cart limits. The Genie conversation separately remembers declared allergy/diet restrictions until the user saves a profile change. A requested allergen not tracked by the dataset (e.g. sesame) fails closed rather than inventing allergy safety.

## REST API

FastAPI OpenAPI docs: http://127.0.0.1:8000/docs. Except health, signup, login and eval token issuance, use a bearer token.

| Method | Path |
|---|---|
| GET | `/api/health` |
| POST | `/api/signup`, `/api/login`, `/api/eval/token` |
| POST | `/api/logout` |
| GET | `/api/context?weather=true` |
| GET / PUT | `/api/profile` |
| GET | `/api/restaurants`, `/api/restaurants/{id}/menu` |
| GET / POST | `/api/cart` |
| POST | `/api/orders/preview`, `/api/orders` |
| GET | `/api/orders`, `/api/orders/{id}`, `/api/orders/{id}/events` |
| POST | `/api/orders/{id}/cancel` |
| POST | `/api/chat`, `/api/chat/stream` |
| POST | `/api/groups` |
| GET / POST | `/api/groups/{invite}`, `/api/groups/{invite}/items` (POST only on items) |

Simulation advances one status per `ORDER_STEP_SECONDS` (default 20 seconds). Cancellation is allowed through ACCEPTED, not after PREPARING. ETA uses Haversine distance over user coordinates at an assumed 25 km/h plus dish prep minutes. Enter latitude/longitude in the profile for address-specific estimates; otherwise the named city center is used. Free-text addresses are stored but not geocoded. The dataset's `is_open` flag is authoritative; the displayed hours are not a separate wall-clock gate. No real transit, delivery, or payment is performed.

### Weather and safety controls

Optional `ENABLE_WEATHER=true` enables the weather button to query the [Open-Meteo forecast API](https://open-meteo.com/en/docs) using the user's **city centre**, not their private delivery coordinates. Results are cached for ten minutes (failures for one minute) with a short timeout. If disabled or unavailable, Genie displays that fact and falls back to time-of-day suggestions; it never fabricates live weather. Check provider terms for non-commercial hackathon use. Both live Open-Meteo responses (`200 OK` when `ENABLE_WEATHER=true`) and offline/disabled fallbacks were verified locally.

The default in-process ingress guard has per-IP limits (auth 120, chat 240, MCP 600, other REST 2400 per minute), per-token chat/MCP limits (60/240 per minute), capped key storage, and a 128 KiB request body limit. Configure these using `.env.example`; the evaluator can make its normal fresh-user requests under these limits. In production, add proxy-level rate limiting, TLS and trusted proxy configuration. Web responses use no-store for API data plus no-referrer, no-sniff and anti-framing headers. Logout revokes the current bearer token. All checkout side effects remain transactional.

## Example walkthrough

1. Use a Bengaluru vegetarian profile with peanut allergy and budget ₹500.
2. Say “order something spicy under 300 that arrives in 30 minutes, no peanuts, I am vegetarian”.
3. Watch `view_cart`, `search_restaurants`, `get_menu`, `add_to_cart`, `preview_order`. See the real cart and total.
4. Try “make it two” or “swap the paneer for something less spicy”; the controller checks the current cart, requests a budget increase if needed, and invalidates the previous preview. If the swap is ambiguous it asks one question.
5. Say “yes” after the preview. See `place_order`; order tracking updates without reloading.
6. Try a conflicting diet or allergen, or a closed restaurant. It must fail closed. Try “something nice” and see the clarifying question.
7. Start a group link, send it to a signed-in friend in the same city, and have them add food. Their selection must meet both profiles and the host budget; only the host's cart is modified. Any previous confirmation becomes stale. A newly created invite replaces the previous link and expires after 24 hours. Keep invitation links private.
8. Try “under ₹300 without dairy”, then “South Indian” — Genie remembers the earlier restrictions. Or ask “show spicy food options”, choose option 1, then separately confirm the preview. If an exact item is unavailable, it offers genuine alternatives and does not silently substitute. Try “300 ke andar teekha veg khana chahiye, moongfali nahi”.

## Reproducible tests and evaluation

Run in the root directory after dependency installation:

```bash
python tests/test_system.py
python tests/test_components.py
python evals/local_eval.py
python evals/recovery_eval.py
# Run live provider evaluation separately when your .env has working keys.
python evals/local_eval.py --mode llm --output evals/live_results.json
# Or run against an already running deployment:
python evals/run_evals.py --base-url http://127.0.0.1:8000
```

The supplied `evals/results.json` is the actual final offline test run, not an estimate. Each intent creates an independent user and exercises HTTP chat and commerce state; valid preview cases have a subsequent explicit `yes` and verify the resulting persisted order. The official MCP SDK integration test exercises real Streamable HTTP separately, including eight schemas, authentication, isolation, replay and stale confirmation rejection. The evaluator counts ambiguous requests and appropriate refusals using the provided expectations. For positive meal requests, an unavailable meal is not counted as a success even if correctly refused. Additional checks verify requested spicy/ETA/dish/quantity/cuisine where specified. Every reported constraint violation is checked from actual cart/order state.

| Metric | Actual offline (`results.json`) | Actual live LLM (`live_results.json`) |
|---|---:|---:|
| Intents run | 40 | 40 |
| Task success | 34/40 (85.0%) | 34/40 (85.0%) |
| Observed constraint violations | 0 | 0 |
| Average tool calls (incl. confirmation) | 3.98 | 3.98 |
| Average per-intent HTTP latency | 64.76 ms | 6,638.06 ms |
| Token usage (input / output) | 0 / 0 | 34,504 / 1,399 |
| Providers used | `offline` | `groq` (`qwen/qwen3.8-27b`, 15), `gemini` (`gemini-3.5-flash-lite`, 20), `offline_fallback` (5 transient/rate-limited), `offline` (17 confirmations) |
| Total LLM cost | $0 | `null` (token rates unset) |
| Integration test cases | 23/23 passing | — |
| Live Supabase PostgreSQL checks | 6/6 passing | — |
| Component test cases | 5/5 passing | — |
| Adversarial security suite | 9/9 groups passing | — |
| Supplemental follow-up recovery | 6/6 completed, 0 violations | — |

Latency varies by machine and provider. Failure analysis is in `evals/FAILURE_ANALYSIS.md`. The original six misses were not silently changed or scored as successes: requested food/restaurants were absent or constrained out in the actual dataset. No synthetic dishes or IDs were added. `evals/recovery_results.json` records six separately executed conversations which resolve those cases after explicitly choosing real alternatives or revising budgets; it is not a 40/40 original result. In the live LLM run, intents 12, 20, 22, 34, and 39 hit transient/rate-limit limits and exercised the deterministic `offline_fallback` safely with zero violations. CI (`.github/workflows/ci.yml`) builds the React + TypeScript frontend, runs tests and both offline/recovery reports on push/pull request, and gates on the established baseline and zero observed violations; the workflow runs on GitHub once pushed.

## Deployment and submission

See `DEPLOYMENT.md` for Docker, public HTTPS, MCP allowed hosts, persistent data, and GitHub publication. A public hosted endpoint and an actual newly created public repository are required at submission; neither was created from the restricted build workspace. You must use your own GitHub/hosting account, then verify the public endpoint with the Inspector or official SDK outside localhost. Do not claim deployment or live provider results until confirmed.

## Structure

```text
twiggy_genie/
  twiggy/commerce.py     database, guardrails, search, cart, confirmations
  twiggy/tools.py        official MCP tools and typed output models
  twiggy/agent.py        intent extraction and safe orchestration
  twiggy/app.py          FastAPI routes, auth, SSE, MCP mounting
  twiggy/security.py     bounded rate limiter, request body and security headers
  twiggy/recommendations.py  city weather / time suggestion integration
  frontend/              React + TypeScript (Vite) frontend served from dist/
  web/                   static fallback UI (used if frontend/dist is absent)
  data/                  original JSON, CSV, intents, dataset README
  tests/test_system.py    actual HTTP + MCP client integration tests
  tests/test_components.py  limiter, weather and LLM response fixtures
  evals/                 runner, actual results, failure analysis
  README.md              this file
  ARCHITECTURE.md        design and safety invariants
  DEPLOYMENT.md          local / Docker / public deployment
  DEMO_WALKTHROUGH.md    judging demo and questions
  SUBMISSION_CHECKLIST.md  verification and submission handoff
  .github/workflows/ci.yml  automatic safety/regression gate
  Dockerfile             deployment image
  docker-compose.yml     persistent SQLite volume
  .env.example           safe configuration template
  run.py                 entry point
  start_windows.bat      Windows setup launcher
```
