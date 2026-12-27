# Architecture and design decisions

## System topology

```mermaid
flowchart TD
    WEB[React + TypeScript Vite App] -->|Bearer REST and SSE| API[FastAPI HTTP API]
    EXT[External MCP assistant] -->|Bearer Streamable HTTP| MCP[Official MCP SDK]
    API --> AG[LangGraph StateGraph Agent]
    AG -->|Optional function calling| LLM[Groq or Gemini]
    AG --> TOOLS[Shared typed tool handlers]
    MCP --> TOOLS
    TOOLS --> DOMAIN[Commerce service and guardrails]
    API --> DOMAIN
    DOMAIN --> CAT[Original JSON catalogue]
    DOMAIN --> DB[(PostgreSQL Supabase / SQLite)]
```

The app is a modular monolith for a small evaluation dataset. REST and MCP share one commerce service rather than duplicating business logic. Genie is orchestrated as a compiled **LangGraph `StateGraph`** (`START → parse_intent → {END | order_action | execute_tools} → END`) that dispatches the same decorated tool handlers in-process (no redundant loopback HTTP); external assistants use the official MCP SDK Streamable HTTP protocol. This avoids divergent safety rules. The controller emits tool start/end events and returns structured outputs; the optional LLM extracts a typed intent plan through provider function calling, not unrestricted shell or URL access. It cannot access the database directly or choose `place_order`. Explicitly parsed safety constraints take precedence over provider results.

## Data model

| Entity | Primary key | Ownership and purpose |
|---|---|---|
| users | random uid | unique email nullable for test profile, scrypt password hash, profile JSON |
| tokens | SHA-256 of bearer token | uid, expiry; never store bearer plaintext in token table |
| carts | uid + dish ID | foreign key to users, quantity positive |
| limits | uid | approved cart cap and additional request diet/allergens |
| confirmations | SHA-256 of confirmation ID | uid, cart fingerprint, expiry, consumed flag, high-total approval; challenge records have no usable ID |
| orders | random order ID | uid, immutable item/price snapshot, total, creation time, cancelled indicator |
| conversations | uid | pending preview ID, budget approval snapshot, last order ID |
| groups | SHA-256 of invitation | host uid, expiry; one active group per host |

Transactions serialize per-user mutations using `pg_advisory_xact_lock(hashtextextended(uid, 0))` on **PostgreSQL (Supabase)** (`DOUBLE PRECISION` timestamps, connection pool via `psycopg[binary]`) and `BEGIN IMMEDIATE` on **SQLite** fallback (used automatically when `DATABASE_URL` is unset or `TWIGGY_DB` is passed for isolated tests/CI). Each operation resolves UID from the valid bearer token, never from arbitrary request parameters. The original restaurant and dish catalogue is immutable in memory and keyed by the supplied IDs. No description text is needed for ranking or safety, so it is omitted from the agent's tool outputs. Group invites allow adding only through the host cart mutation and never grant host checkout permissions.

## Confirmation and safety flow

```mermaid
flowchart TD
    A[User request] --> B[Parse constraints]
    B --> C{Ambiguous?}
    C -->|Yes| Q[Ask one question]
    C -->|No| S[Search and validate]
    S --> D[Edit cart transaction]
    D --> E{Total above 2000?}
    E -->|Yes| H[Additional approval required]
    H -->|Explicit yes| P[Issue preview ID]
    E -->|No| P
    P --> W[Wait for explicit yes]
    W --> V{ID valid and cart unchanged?}
    V -->|No| X[Reject]
    V -->|Yes| O[Revalidate and place atomically]
```

Every add/set/replace validates the resulting whole cart in a transaction, with rollback on error. The strictest of profile and request restrictions is enforced. Search is advisory, not an authority: direct calls to `add_to_cart` cannot bypass checks. Price is loaded from the catalogue; the user or agent cannot provide unit price. Quantity is bounded to 100 per dish, and budget bounded to INR 100,000. Restaurant city and authoritative `is_open` are validated again at placement. Cart snapshots and profile changes invalidate prior confirmation IDs. The high-total challenge creates a fingerprint-bound record; acknowledging an amount without an earlier challenge fails. Orders and confirmation consumption happen atomically. The simulator calculates state from elapsed wall time, so restart does not reset status. Cancellation uses the current computed state.

## Threat model and limits

- **Untrusted assistant:** authenticated MCP tools can receive arbitrary arguments. Domain rules, user isolation, and confirmation validity are enforced regardless of model behavior. An external assistant is still responsible for truthful human approval, especially explicit budget override and high-total acknowledgement; the protocol cannot attest to a real person's utterance.
- **Prompt injection:** catalogue descriptions are never delivered to agent/LLM. Model sees only user text for intent extraction and cannot place orders. Explicit parsed constraints take precedence over LLM fields, generic/adjectives are sanitized from `query`, and failed `alternative` choice queries do not stick across subsequent fresh turns. Browser inserts data with `textContent`, not raw HTML.
- **Cross-user access:** bearer tokens are random, hashed and expire after seven days. Every cart, profile, order and confirmation query is scoped to the authenticated UID. Group sharing is a narrow link-based opt-in, only same-city safe additions.
- **Stale state and replay:** confirmed cart fingerprint and expiration checked transactionally. A changed order amount requires a new preview. Numbered options also have a five-minute expiry and cart fingerprint; choosing an option cannot place an order. Web agent serializes per-user chat requests/profile changes within a single worker; run a single application worker for this demo. Multiple workers should use DB-backed conversation leases and distributed rate limiting before production.
- **Public deployment:** TLS at ingress, exact MCP allowed hosts/origins, persistent disk and private server secrets are required. The single-worker demo includes bounded per-IP and per-token rate limits, bounded request bodies, API cache-control headers and token revocation. Email verification, distributed abuse controls, real geocoding, payments, production monitoring and real-time road routing are not included. Eval token issuance must remain accessible for automated scoring, but should be disabled or rate limited in a general public production service.
- **Unknown allergens and conversation memory:** the original dataset only tracks seven allergens. Untracked allergen requests fail closed; generalized nut exclusion covers peanut and tree nut. The agent remembers allergy/diet restrictions through structured state and can only tighten them until a profile update. Stricter cart diet/allergens and delivery cap survive cart edits, search, preview and placement. Even the preview writes stricter restrictions transactionally before issuing its ID.
- **Weather:** optional, explicitly requested city-centre Open-Meteo data is sent only as latitude/longitude of a known city; no delivery address or account identifiers. Fixed host, bounded timeout and cache; provider failure falls back to a disclosed time-of-day suggestion. Suggestions use the normal safe search and confirmation flow.
- **Allergy limitations:** dataset contains declared allergens only, not cross-contact or kitchen certification. No real-food allergy safety claim is made. Real ordering would require verified ingredient/cross-contact data and careful human review.

## Decisions and further work

- **PostgreSQL (Supabase) + SQLite fallback:** `DATABASE_URL` connects to Supabase PostgreSQL with full advisory-locked ACID transactions and Row Level Security enabled in Supabase (Data API disabled). SQLite remains an automatic zero-config fallback for isolated local tests and CI.
- Delivery time uses Haversine distance and assumed travel speed, not a maps API. City centers are used if coordinates are absent.
- The deterministic parser is not a complete natural-language model. Live LLM configuration expands understanding but must be evaluated on the actual credentials and provider versions. Confirmation and safety remain deterministic regardless of provider.
- Public deployment, real provider calls, and browser microphone permissions depend on the deployment environment and user account access. No secrets are shipped.
