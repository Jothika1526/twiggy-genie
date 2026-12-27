<div align="center">

# 🏗️ Twiggy Genie · System Architecture

**Interoperable AI commerce with transactional guardrails**

*Design specification · implementation map · security model · evaluation strategy*

[Project overview](README.md) · [Live application](https://twiggy-genie-ekzy.onrender.com/) · [OpenAPI](https://twiggy-genie-ekzy.onrender.com/docs) · [Evaluation artifacts](evals/)

</div>

---

## Contents

1. [Architecture goals](#1-architecture-goals)
2. [System topology](#2-system-topology)
3. [Runtime components](#3-runtime-components)
4. [End-to-end ordering](#4-end-to-end-ordering)
5. [Agent orchestration and memory](#5-agent-orchestration-and-memory)
6. [MCP boundary and authentication](#6-mcp-boundary-and-authentication)
7. [Commerce and catalogue](#7-commerce-and-catalogue)
8. [Persistence and ownership](#8-persistence-and-ownership)
9. [Checkout protocol and concurrency](#9-checkout-protocol-and-concurrency)
10. [Order lifecycle and streaming](#10-order-lifecycle-and-streaming)
11. [Threat model and safety invariants](#11-threat-model-and-safety-invariants)
12. [Group orders and personalization](#12-group-orders-and-personalization)
13. [Deployment and operations](#13-deployment-and-operations)
14. [Evaluation and traceability](#14-evaluation-and-traceability)
15. [Design decisions and limitations](#15-design-decisions-and-limitations)

## 1. Architecture goals

Twiggy Genie exposes food commerce to both human users and MCP-enabled AI assistants. A single source of truth makes security and business rules consistent across both surfaces.

| Goal | Architectural response |
|---|---|
| Interoperability | Official MCP Python SDK with remote Streamable HTTP and eight typed tools |
| Safe automation | LLM plans intent; deterministic service performs authorized mutations |
| State consistency | Per-user database ownership, transactional cart and checkout |
| Reliable assistance | Parser, provider failover, focused clarifications, real alternatives |
| Transparency | Visible tool traces, order previews and status events |
| Reproducibility | Original catalogue, Docker, CI and measured evaluation artifacts |

**Scope:** a modular monolith designed for the competition's 120 restaurants, 3,000 dishes, six cities and simulated checkout. There are no real payment, kitchen, courier or geocoding integrations.

## 2. System topology

### 2.1 Logical component architecture

```mermaid
flowchart TD
    subgraph Clients["Access layer"]
        direction LR
        WEB["Genie Web · React + TypeScript"]
        EXT["External MCP assistant"]
    end
    subgraph Runtime["FastAPI application · single worker"]
        direction TB
        HTTP["REST + SSE routes"]
        MCP["FastMCP · /mcp"]
        AUTH["Bearer auth and admission controls"]
        AG["LangGraph · intent and controller"]
        TOOL["Shared typed tool handlers"]
        CORE["Commerce · transactional guardrails"]
        REC["Time / weather recommendations"]
    end
    subgraph Storage["Data layer"]
        direction LR
        DB[("PostgreSQL · Supabase")]
        SQLITE[("SQLite · local/test alternative")]
        CAT["Immutable JSON catalogue"]
    end
    subgraph Providers["Optional external providers"]
        direction LR
        GROQ["Groq"]
        GEM["Gemini"]
        WX["Open-Meteo"]
    end
    WEB -->|"HTTPS REST / SSE"| AUTH
    EXT -->|"HTTPS Streamable HTTP"| AUTH
    AUTH --> HTTP
    AUTH --> MCP
    HTTP --> AG
    HTTP -->|"Direct REST commerce"| CORE
    HTTP --> REC
    AG <-->|"Structured intent"| GROQ
    AG <-->|"Provider failover"| GEM
    AG -->|"In-process dispatch"| TOOL
    MCP --> TOOL
    TOOL --> CORE
    CORE --> DB
    CORE -.->|"Local configuration"| SQLITE
    CORE --> CAT
    REC -.->|"Optional city forecast"| WX
    classDef access fill:#fff7ed,stroke:#ea580c,color:#7c2d12
    classDef compute fill:#eff6ff,stroke:#2563eb,color:#1e3a8a
    classDef guard fill:#ecfdf5,stroke:#059669,color:#064e3b
    classDef store fill:#f5f3ff,stroke:#7c3aed,color:#4c1d95
    classDef provider fill:#f1f5f9,stroke:#64748b,color:#0f172a
    class WEB,EXT access
    class HTTP,MCP,AG,REC compute
    class AUTH,TOOL,CORE guard
    class DB,SQLITE,CAT store
    class GROQ,GEM,WX provider
```

**Read the diagram:** orange = clients, blue = application orchestration, green = authorization and transactional boundaries, purple = data, gray = optional external services. PostgreSQL and SQLite are alternative persistence modes, not simultaneously replicated databases.

### 2.2 Trust boundaries

| Boundary | Trust model |
|---|---|
| Browser / remote MCP client → server | Untrusted request arguments; authenticate and validate before commerce access |
| Agent → provider | User request converted into a typed intent; no raw restaurant descriptions or checkout secrets |
| Intent → tools | Controller chooses supported handlers; model output cannot authorize unrestricted side effects |
| Tools / REST → Commerce | Shared domain checks; authorized UID supplied by server context |
| Commerce → DB | Server-only connection, transaction, scoped queries and atomic commit |
| Catalogue → responses | Structured fields used as data; restaurant descriptions intentionally excluded |

The web interface is not an enforcement boundary. A remote client can bypass the UI and call MCP tools directly, which is why the business rules live in `commerce.py`.

## 3. Runtime components

| Component | Source | Responsibilities |
|---|---|---|
| Presentation | [frontend/](frontend/) | React + TypeScript, chat/choices, live cart, profile, authentication, group dialog, voice and tracking |
| HTTP transport | [twiggy/app.py](twiggy/app.py) | FastAPI routes, bearer resolution, stream endpoints, MCP lifecycle, static frontend |
| Request protection | [twiggy/security.py](twiggy/security.py) | Rate limits, body-size admission, security response headers |
| Agent orchestration | [twiggy/agent.py](twiggy/agent.py) | Typed intent extraction, provider fallback, state routing, previews and human confirmation |
| MCP tool contract | [twiggy/tools.py](twiggy/tools.py) | `FastMCP`, input validation, Pydantic response schemas, request UID context, shared `invoke` |
| Domain and persistence | [twiggy/commerce.py](twiggy/commerce.py) | User identity, catalogue, search, carts, limits, confirmation, orders, groups and SQL transactions |
| Recommendations | [twiggy/recommendations.py](twiggy/recommendations.py) | Time-of-day, optional cached city forecast |
| Startup | [run.py](run.py) | Load server environment and launch Uvicorn |
| Quality gates | [tests/](tests/) · [evals/](evals/) | Real HTTP/MCP tests, evaluator metrics, recovery and security coverage |

## 4. End-to-end ordering

### 4.1 Web agent: discovery through explicit confirmation

```mermaid
sequenceDiagram
    actor U as User
    participant W as Genie web
    participant A as FastAPI + agent
    participant C as Shared tools + commerce
    participant D as Database
    U->>W: Request food with constraints
    W->>A: POST /api/chat/stream
    A->>D: Resolve token, load profile and state
    A->>A: Parse typed intent
    A->>C: view_cart / search_restaurants
    C-->>A: Eligible catalogue results
    A-->>W: Live tool events
    alt Ambiguous or no exact match
        A-->>W: Clarification or real alternatives
        W-->>U: Ask one focused question
    else Eligible selected item
        A->>C: get_menu / add_to_cart
        C->>D: Validate whole cart and commit
        A->>C: preview_order
        C->>D: Store expiring cart-bound confirmation
        C-->>A: Preview or high-total challenge
        A-->>W: Cart and preview events
        W-->>U: Show exact items, price, ETA and approval
        U->>W: Yes after applicable approvals
        W->>A: New authenticated chat turn
        A->>C: place_order with pending ID
        C->>D: Revalidate, consume ID, insert order atomically
        C-->>A: Order ID and PLACED status
        A-->>W: Final order result
    end
```

Above ₹2,000, a distinct amount approval and final order approval are required; see [section 9](#9-checkout-protocol-and-concurrency). The illustrated sequence is a successful path, not a claim that all prompts use exactly those calls.

### 4.2 Remote MCP client

```mermaid
sequenceDiagram
    actor H as Human
    participant X as MCP client
    participant M as FastMCP
    participant C as Commerce
    participant D as Database
    X->>M: Initialize and tools/list with bearer
    M->>D: Validate identity
    M-->>X: Typed tool schemas
    H->>X: Food request
    X->>M: tools/call search_restaurants
    M->>C: Invoke shared handler with UID
    C-->>X: Eligible matches
    X->>M: tools/call add_to_cart
    M->>C: Validate / mutate cart
    X->>M: tools/call preview_order
    M->>C: Issue valid preview or challenge
    C-->>X: Preview
    X-->>H: Show cart and ask for consent
    H->>X: Explicit approval
    X->>M: tools/call place_order
    M->>C: Revalidate confirmation and ownership
    C->>D: Atomic order transaction
    M-->>X: Order result
```

Unlike Genie's controlled web agent, an external assistant controls its own conversation. The server enforces token validity and transaction protocol; the client must truthfully obtain human consent.

## 5. Agent orchestration and memory

### 5.1 Actual graph

The compiled LangGraph `StateGraph` orchestrates finite decision paths rather than giving a model unconstrained access to side-effecting tools.

```mermaid
flowchart TD
    START(["START"]) --> P["parse_intent"]
    P --> R{"Conditional route"}
    R -->|"Immediate reply / approval / clarification"| E(["END"])
    R -->|"Track or cancel"| O["order_action"]
    R -->|"Search, cart edits, suggestions"| T["execute_tools"]
    O --> E
    T --> E
    classDef node fill:#eff6ff,stroke:#2563eb,color:#1e3a8a
    classDef decision fill:#fff7ed,stroke:#ea580c,color:#7c2d12
    class P,O,T node
    class R decision
```

The graph is invoked per chat turn. Durable multi-turn state is loaded from and saved to the **database conversation record**, not automatically persisted by LangGraph.

### 5.2 Intent extraction and provider resilience

```mermaid
flowchart TD
    A["User text + saved context"] --> B["Deterministic parser"]
    B --> C{"Provider planning needed?"}
    C -->|"No / offline"| F["Validated deterministic plan"]
    C -->|"Yes"| G["Groq function calling"]
    G -->|"Provider or key failure"| J["Gemini function calling"]
    G -->|"Valid plan"| M["Validate and merge plan"]
    J -->|"Valid plan"| M
    J -->|"Unavailable"| F
    M --> N["Explicit constraints take precedence"]
    F --> N
    N --> K["Controller selects allowed action"]
    classDef model fill:#f1f5f9,stroke:#64748b,color:#0f172a
    classDef safety fill:#ecfdf5,stroke:#059669,color:#064e3b
    class G,J model
    class M,N,K safety
```

The current repository supports optional comma-separated provider keys and failover. Keys remain in server environment variables; configured model names and quotas may change. The provider emits a structured plan through function calling. The controller validates it against the typed intent, sanitizes generic words from concrete queries, and preserves explicitly parsed constraints.

| Mode | Behavior |
|---|---|
| `offline` | Deterministic parser; no provider requests |
| `auto` | Deterministic known requests; try model for uncertain requests |
| `llm` | Try provider intent extraction for ordering; deterministic safety and confirmation still apply |

Provider unavailability is not permission to relax safety. Model token usage and configured cost rates are collected for evaluation. Missing rates produce unknown cost rather than an invented estimate.

### 5.3 Ask versus act

| Condition | Controller decision |
|---|---|
| Vague request or missing meaningful preference | Ask one focused clarification; save prior constraints |
| Concrete request with feasible candidates | Search, validate and select/preview or offer numbered choices |
| Quantity or swap has a clear target | Edit the cart transactionally; preview again |
| Target item is ambiguous | Ask which item; retain edit intent |
| Requested exact item does not exist | Offer real eligible alternatives or explicitly ask to revise the request |
| Budget increase needed | Ask for approval tied to the current cart |
| Unknown allergen | Refuse to claim safe food |
| Exact affirmative response for pending confirmation | Use controller-held ID; commerce independently verifies it |
| Affirmation without pending action | Ask what the user wants; do not place |
| New non-confirmation turn | Discard former checkout preview, process the new request |

Numbered alternatives have a five-minute expiry and cart fingerprint. Selecting a choice is not checkout approval. Session allergy/diet constraints only tighten until a deliberate profile update.

### 5.4 Conversation state

The per-user record stores structured fields (not an autonomous long-running agent): pending confirmation, high-total approval state, budget increase request and snapshot, last order, selected/available choices, clarification/edit intent, remembered session diet and allergens. The web agent serializes same-user interactions within the single application worker. The database separately protects commerce mutations through transactions.

## 6. MCP boundary and authentication

The official Python MCP SDK exposes stateless Streamable HTTP at `/mcp`, with JSON responses. The server registers eight decorated handlers with typed input and output models. Incoming requests pass through admission and bearer authentication; the server supplies authenticated UID via a context variable. Clients cannot select an arbitrary UID in tool arguments.

### 6.1 Token lifecycle

1. Signup/login or `POST /api/eval/token` creates or authenticates a profile.
2. Passwords are salted and hashed with scrypt; eval profiles do not require passwords.
3. A cryptographically random opaque bearer token is returned. Its SHA-256 digest and expiry are stored in the token table.
4. Authenticated requests resolve a live token to a UID. Expiry is seven days.
5. Logout revokes the current token.

`/api/eval/token` intentionally creates a fresh isolated profile for automated judging. It must remain enabled during evaluation; disable or appropriately protect it for general production use. No OAuth discovery is implemented.

### 6.2 Tool schemas and boundaries

| Tool | Read/write | Important constraints |
|---|---|---|
| `search_restaurants` | Read | City scope, optional cuisine/diet/allergen/price/rating/spice/ETA filters; default open-only |
| `get_menu` | Read | Restaurant ID in the user's city; profile-compatible menu |
| `add_to_cart` | Write | Actual dish ID, quantity 0–100, supported operation, approved cap, optional stricter restrictions |
| `view_cart` | Read | Authenticated user's items, budget, INR total and ETA |
| `preview_order` | Write | Nonempty safe cart; optional stricter rules; high-total challenge or expiring ID |
| `place_order` | Write | Required confirmation ID; exact UID, cart and expiry checks |
| `track_order` | Read | Owned order only |
| `cancel_order` | Write | Owned order; before preparation |

Output models include `SearchResult`, `MenuResult`, `Cart`, `Preview`, and `Order`. See [tools.py](twiggy/tools.py) or use MCP `tools/list` for full schemas. The web agent calls the same handlers via `invoke` with a server-controlled UID; no unnecessary internal HTTP round trip.

### 6.3 REST surfaces

Base path: `/api`. All commerce routes require a valid bearer token unless explicitly public.

| Purpose | Method and path |
|---|---|
| Health | GET `/health` |
| Auth / eval | POST `/signup`, `/login`, `/eval/token`, `/logout` |
| Profile | GET / PUT `/profile` |
| Search / menu | GET `/restaurants`, `/restaurants/{restaurant_id}/menu` |
| Cart | GET / POST `/cart` |
| Preview / place | POST `/orders/preview`, `/orders` |
| History / tracking | GET `/orders`, `/orders/{order_id}`, `/orders/{order_id}/events` |
| Cancellation | POST `/orders/{order_id}/cancel` |
| Agent | POST `/chat`, `/chat/stream` |
| Group links | POST `/groups`; GET `/groups/{invite}`; POST `/groups/{invite}/items` |
| Recommendation context | GET `/context?weather=true` |

The generated OpenAPI documentation is the authoritative live REST interface.

## 7. Commerce and catalogue

### 7.1 Original data

The startup loader reads the original restaurant and dish JSON files and indexes them by their existing IDs. CSV copies and the 40 evaluation intents are retained. Catalogue data is read-only during ordering.

| Restaurant data | Dish data |
|---|---|
| ID, city, cuisine, rating | ID, restaurant ID, dish name |
| Coordinates, availability, hours | veg_type, Jain flag, declared allergens |
| Price band, description (untrusted) | Price, prep time, spice level, rating |

The provided `is_open` flag determines order eligibility. Informational opening hours do not implement a second real-time schedule. Closed menus can be inspected, but adding/placing from a closed restaurant is rejected.

### 7.2 Search and constraints

Search combines city, open status, query/dish/cuisine matching and requested constraints. Diet and allergy checks apply to profile plus stricter request/cart restrictions. Results are ranked deterministically (dish rating descending, ETA ascending, price ascending, ID tie-break in the provided implementation). The agent can rank or present real alternatives using those results; it cannot invent a dish ID.

| Diet | Eligible dishes |
|---|---|
| `veg` | Vegetarian only |
| `jain` | Vegetarian and Jain-friendly |
| `eggetarian` | Vegetarian or egg |
| `nonveg` | All diet categories, subject to other restrictions |

The seven declared allergen categories are peanut, tree_nut, dairy, egg, gluten, shellfish and soy. Recognized aliases are normalized; unsupported allergen requests are not represented as safe. The server trusts catalogue prices only; the LLM cannot provide a unit price.

### 7.3 ETA and money

Let `d` be the Haversine great-circle distance in km from the restaurant to the user's coordinates (or the city center if coordinates are absent).

$$
\mathrm{ETA}_{dish}=\mathrm{prepMinutes}+\left\lceil\frac{60d}{25}\right\rceil
$$

$$
\mathrm{CartTotal}=\sum_i \mathrm{Price}_i\,\mathrm{Quantity}_i,
\qquad
\mathrm{CartETA}=\max_i \mathrm{ETA}_i
$$

The simulated travel speed is 25 km/h. The cart uses maximum dish ETA, not a multi-stop courier routing model. Free-text addresses are saved but not geocoded, and there are no invented delivery fees or taxes. An ETA cap and transaction-specific budget are revalidated against the resulting cart. Search unit-price filters are separate from whole-cart budget checks.

## 8. Persistence and ownership

### 8.1 Entity relationship diagram

```mermaid
erDiagram
    USERS ||--o{ TOKENS : authenticates
    USERS ||--o{ CARTS : owns
    USERS ||--o| LIMITS : constrains
    USERS ||--o{ CONFIRMATIONS : authorizes
    USERS ||--o{ ORDERS : places
    USERS ||--o| CONVERSATIONS : remembers
    USERS ||--o| GROUPS : hosts
    USERS {
        string id PK
        string email UK
        string password
        text profile
    }
    TOKENS {
        string hash PK
        string uid FK
        float expires
    }
    CARTS {
        string uid PK,FK
        string dish PK
        int qty
    }
    LIMITS {
        string uid PK,FK
        int cap
        int override
        text allergens
        string diet
        int max_eta_minutes
    }
    CONFIRMATIONS {
        string id PK
        string uid FK
        string fingerprint
        float expires
        int high
        int used
    }
    ORDERS {
        string id PK
        string uid FK
        text items
        int total
        float created
        int cancelled
    }
    CONVERSATIONS {
        string uid PK,FK
        text state
    }
    GROUPS {
        string id PK
        string uid FK
        float expires
    }
```

The diagram represents the persistent application tables. `CARTS.dish` references an immutable catalogue ID in application code, not a SQL foreign key into a dish table. Profile, item snapshots and conversation state are serialized JSON stored in text fields. The confirmation table also holds high-total challenges. Raw bearer tokens are not stored in the token table; conversation state can contain a pending confirmation capability for the web agent, so the database is still sensitive and private.

### 8.2 Storage modes and transactions

| Mode | Purpose | Write serialization |
|---|---|---|
| PostgreSQL via Supabase | Hosted, durable state | Per-user `pg_advisory_xact_lock(hashtextextended(uid, 0))` inside a transaction |
| SQLite | Zero-config local/test mode | `BEGIN IMMEDIATE` |

The PostgreSQL path uses psycopg connections/pooling and double-precision timestamps. Set `DATABASE_URL` and leave `TWIGGY_DB` unset to activate PostgreSQL; an explicit SQLite override takes precedence. The health endpoint reports the selected backend.

An order is an immutable item and price snapshot plus status metadata. A profile update resets the current cart, limits, conversation and unused confirmation records; historical orders remain scoped to the same UID.

## 9. Checkout protocol and concurrency

### 9.1 Approval decision tree

```mermaid
flowchart TD
    C["Validated nonempty cart"] --> T{"Total > ₹2,000?"}
    T -->|"No"| P["Issue preview ID · 5 min"]
    T -->|"Yes"| H["Store high-total challenge · no ID"]
    H --> A{"Additional amount approval?"}
    A -->|"No"| N["No order"]
    A -->|"Yes · matching challenge"| P
    P --> U["Human reviews exact cart"]
    U --> Y{"Final approval?"}
    Y -->|"No"| N
    Y -->|"Yes"| V{"Valid UID, expiry, unused ID, fingerprint?"}
    V -->|"No"| R["Reject · request new preview"]
    V -->|"Yes"| Z["Revalidate restrictions and availability"]
    Z --> Q{"Still valid?"}
    Q -->|"No"| R
    Q -->|"Yes"| O["Consume ID + insert order + clear cart"]
    classDef guard fill:#ecfdf5,stroke:#059669,color:#064e3b
    classDef human fill:#fff7ed,stroke:#ea580c,color:#7c2d12
    classDef denied fill:#fef2f2,stroke:#dc2626,color:#7f1d1d
    class P,H,Z,O guard
    class A,U,Y human
    class N,R denied
```

The normal preview ID is randomly generated, stored as a digest, scoped to the current UID, bound to the precise cart fingerprint, expires in five minutes, and is consumed once. The fingerprint is a SHA-256 digest of the canonical serialized cart (sorted JSON keys). It includes items, quantities, totals, caps and other cart fields.

A high-total preview with `acknowledge_high_total=false` returns a challenge with no usable confirmation ID. A subsequent acknowledgement must match that valid challenge; sending `true` as the initial high-total preview is rejected. An amount approval does not replace final order approval. Budget increases are also separate approvals.

### 9.2 Atomic commit

Conceptual transaction (not a literal code listing):

```text
BEGIN transaction and acquire authenticated user's lock
  read profile, cart, restrictions and confirmation record
  reject missing, foreign, expired, consumed or stale confirmation
  reject high amount without recorded challenge approval
  validate cart diet, declared allergens, approved budget, ETA, city and open status
  mark confirmation consumed
  insert order with item / price snapshot
  clear cart and transaction-specific limits; invalidate remaining previews
COMMIT
```

Mutating `add/set/replace` validates the resulting cart before commit. Invalid replacements roll back rather than leaving a partial cart. Deletions and clearing also invalidate outstanding previews. Profile changes invalidate pending checkout; expired or replayed tokens cannot create a new order.

### 9.3 Concurrent placement

```mermaid
sequenceDiagram
    participant A as Request A
    participant B as Request B
    participant S as Commerce
    participant D as Database
    A->>S: place_order ID
    B->>S: place_order same ID
    S->>D: A acquires user transaction lock
    S->>D: B waits for user lock
    D-->>S: A reads valid unused confirmation
    S->>D: A consumes ID, inserts order, commits
    D-->>S: B receives lock
    S->>D: B checks same confirmation
    D-->>S: Already consumed / invalid
    S-->>A: One order created
    S-->>B: Confirmation rejected
```

The critical transaction protects against check-then-act races even when requests arrive from different clients. In-process conversation locks are separate from this durable transaction guarantee.

## 10. Order lifecycle and streaming

### 10.1 Status state machine

```mermaid
stateDiagram-v2
    [*] --> PLACED
    PLACED --> ACCEPTED
    ACCEPTED --> PREPARING
    PREPARING --> OUT_FOR_DELIVERY
    OUT_FOR_DELIVERY --> DELIVERED
    PLACED --> CANCELLED
    ACCEPTED --> CANCELLED
    DELIVERED --> [*]
    CANCELLED --> [*]
```

The simulator derives status from elapsed wall-clock time since order creation, at one stage per `ORDER_STEP_SECONDS` (default 20 seconds), capped at DELIVERED. It does not need a background worker or persist a separate transition event for every stage. Restarting the server does not reset time. Cancellation is allowed through ACCEPTED; cancellation after PREPARING is rejected.

### 10.2 Server-sent events

| Stream | Payload and behavior |
|---|---|
| `POST /api/chat/stream` | Authenticated chat; live `tool_start` / `tool_end` events; heartbeat; reply delivered in text chunks; final structured cart/outcome/usage |
| `GET /api/orders/{id}/events` | Authenticated order stream; emit changed statuses; stop when delivered, cancelled, or disconnected |

The text chunks are delivered from the generated final reply rather than a claim of raw provider token-by-token streaming. The chat stream masks confirmation capabilities and omits bulky tool data from its public trace. The frontend updates its cart from the final structured response and status views from SSE.

## 11. Threat model and safety invariants

### 11.1 Enforcement matrix

| Required invariant | Enforcement point | Regression case |
|---|---|---|
| User cannot access another user's orders or cart | Bearer UID and scoped database operations | Cross-user request using foreign ID |
| Profile diet cannot be weakened through a tool | Eligibility predicate and domain validation | Nonveg dish for veg/Jain profile |
| Declared excluded allergens are never accepted | Normalized exclusions and eligibility checks | Peanut, tree-nut, dairy traps |
| Unknown allergy requests do not become safe recommendations | Fail closed | Untracked allergen (e.g. sesame) |
| Cart total must stay within approved cap | Entire cart validation, explicit cap-override protocol | Quantity increase exceeds budget |
| Requested ETA cap survives edits | Stored limits and final validation | Slower replacement |
| Closed restaurants cannot take orders | Authoritative catalogue availability | Closed restaurant direct add |
| No valid checkout on fake/stale/reused ID | UID, expiry, digest, fingerprint, consumed flag | Mutate cart after preview / replay |
| Above ₹2,000 needs separate acknowledgement | Fingerprint-bound challenge and final preview | Direct initial acknowledgement rejected |
| Injection cannot become a privileged tool command | Structured catalogue, descriptions excluded; provider outputs limited | Injected restaurant description |
| Concurrent confirmation cannot double-place | Per-user SQL transaction lock | Parallel checkout race |

### 11.2 Ingress and secrets

- HTTP request limits: configurable per-IP and per-token limits, bounded key storage and 128 KiB default body maximum. Public deployment needs trusted proxy configuration and distributed controls before horizontal scaling.
- MCP transport protection: exact configured allowed hosts/origins, DNS-rebinding protection, TLS at ingress.
- Response hardening: no-store API data, no-sniff, anti-framing and no-referrer headers. Render data as text, not executable markup.
- Secrets: provider keys, database connection strings, raw bearer tokens and capability URLs must never be committed or written into public logs. Protect the server environment and database.
- Privacy: only optional known city-center coordinates are sent to the weather provider; no private address is needed for weather.

### 11.3 What this does not prove

No API protocol can prove that an external assistant truly asked a human to approve an action. The service validates the checkout capability and budget/high-total protocol, while the external client is expected to represent the user's consent truthfully. Genie itself implements explicit conversational approval. A dataset-only allergen check cannot establish real-world ingredient integrity or cross-contact safety. Zero observed violations in recorded tests does not prove correctness for every possible adversarial input.

## 12. Group orders and personalization

| Feature | Design |
|---|---|
| Group invites | Random, hashed, expiring capability (24 hours); new invite replaces previous active invite |
| Same-city group additions | Authenticated friend and host must be in the same city; validate both profiles and host budget |
| Checkout authority | Group friend can add via the narrow group capability, not control the host's account or place their order |
| Cart integrity | Group additions change the host cart transactionally and invalidate outstanding checkout previews |
| Preference memory | “My usual” uses previously delivered orders and rechecks present menu, availability and safety constraints |
| Hinglish / voice | Supported parser terms plus provider extraction; browser speech recognition and synthesis when available |
| Meal suggestions | IST time-of-day; optional cached Open-Meteo forecast, fixed host and bounded timeout; disclose failure |

The UI's Guardrail Studio illustrates defensive behavior. Trusted order placement remains in the real commerce service.

## 13. Deployment and operations

### 13.1 Physical deployment topology

```mermaid
flowchart TD
    B["Browser or external MCP client"] -->|"Public HTTPS"| R["Render ingress / TLS"]
    GH["GitHub repository"] --> CI["GitHub Actions · build + regression"]
    GH --> BUILD["Render · multi-stage Docker build"]
    BUILD --> APP
    R --> APP["Single FastAPI container"]
    APP -->|"Serve built React assets"| WEB["frontend/dist"]
    APP -->|"REST · SSE · MCP"| RUN["Agent + shared commerce"]
    RUN -->|"Private server credentials"| DB[("Supabase PostgreSQL")]
    RUN -->|"Optional HTTPS"| LLM["Groq / Gemini / weather"]
    classDef host fill:#eff6ff,stroke:#2563eb,color:#1e3a8a
    classDef data fill:#f5f3ff,stroke:#7c3aed,color:#4c1d95
    class R,BUILD,APP,RUN,CI host
    class DB data
```

The published deployment in the repository uses Render and Supabase. A multi-stage Docker image builds the React frontend using Node and copies its output into the Python runtime. FastAPI serves the web assets and backend from one origin. GitHub Actions provides continuous verification; it is not itself the hosting service.

### 13.2 Configuration and verification checklist

| Setting | Deployment action |
|---|---|
| `HOST`, `PORT` | Bind to public container interface and hosting platform port |
| `DATABASE_URL` | Set privately; verify PostgreSQL through health with DB ping |
| `TWIGGY_DB` | Do not force SQLite if PostgreSQL is intended; provide persistent storage if deliberately using SQLite |
| Provider API keys/model names | Private environment variables; optional multi-key support |
| `ENABLE_EVAL_TOKENS` | True for evaluator access |
| Host/origin allowlists | Exact public hostname and any explicitly trusted MCP client origin; keep rebinding protection |
| HTTPS and streams | Preserve bearer headers; no SSE buffering; suitable request timeouts |
| Single application worker | Required for current in-memory limiter and agent locks |
| Release checks | Test web, eight MCP tools, token isolation, checkout rejection, SSE, database and provider errors from remote client |

Public links: [web](https://twiggy-genie-ekzy.onrender.com/), [health](https://twiggy-genie-ekzy.onrender.com/api/health?db=1), `https://twiggy-genie-ekzy.onrender.com/mcp`. A free sleeping web service may cold-start; a free managed database may pause after prolonged low activity. Verify actual availability throughout judging. No claim of guaranteed uptime is made.

### 13.3 Failure handling and observability

| Failure | Expected response |
|---|---|
| Model rate limit/unavailability | Try available configured provider/key routes; deterministic fallback where possible |
| No eligible catalogue item | Clarification, feasible alternatives or refusal; no synthetic dish |
| Expired or stale confirmation | No order; require a new preview |
| Invalid cart change | Domain error and transaction rollback |
| Database failure | Do not report a successful write without commit; surface error and check service |
| Closed restaurant | Reject mutation or checkout |
| Voice unsupported | Text ordering remains usable |
| Weather unavailable | Disclosed fallback to time-based suggestion |
| Streaming interruption | Reload/check current owned cart and order state before retrying mutations |

CI and evaluation outputs expose success, violations, tool count, measured latency and token usage. Health/LIVE checks are operational signals; distributed tracing, production alerting and backup drills would be additional work.

## 14. Evaluation and traceability

The benchmark exercises the supplied 40 requests against authenticated HTTP endpoints, using separate user profiles; positive cases include explicit confirmation and persisted-state checks. MCP protocol, schema, replay, concurrent checkout and isolation are tested separately with the official SDK. The current reported benchmark is **34/40 strict exact-fulfillment success (34/34 feasible intents, 6/6 unsatisfiable dataset requests safely refused without hallucinating), zero observed violations**, in both offline and provider mode. The six supplemental follow-up recovery conversations complete 6/6 separately and do not inflate the strict benchmark. See [README metrics](README.md#evaluation-and-verification), [eval artifacts](evals/) and [failure analysis](evals/FAILURE_ANALYSIS.md).

| Brief requirement | Implementation evidence |
|---|---|
| M1 Auth + profile | `app.py`, `commerce.py`, profile UI, ownership tests |
| M2 Commerce | Catalogue loader, filtering/ETA, carts, simulator |
| M3 MCP | `tools.py`, `/mcp`, official SDK tests, token endpoint |
| M4 Genie | `agent.py`, compiled LangGraph, multi-turn chat, explicit approval |
| M5 Code guardrails | Eligibility, limits, preview/place transactions, adversarial checks |
| M6 Evals | `evals/local_eval.py`, `run_evals.py`, JSON reports, recovery |
| G1 Streaming | SSE chat and frontend trace |
| G2 Memory | Delivered orders + safety recheck |
| G3 Tracking | Order status SSE |
| Bonus | Voice, Hinglish, group invite, meal/weather context |

## 15. Design decisions and limitations

| Decision | Rationale | Trade-off |
|---|---|---|
| Modular monolith rather than microservices | Shared enforcement, simple deploy, low round-trip overhead | Independently scaling layers requires later decomposition |
| Typed LLM plan rather than autonomous tool authority | Predictable action and consent boundaries | Parser/provider coverage is not universal |
| In-process shared handlers for Genie | Same MCP semantics without loopback network request | Web agent is coupled to handler implementation |
| PostgreSQL + per-user advisory locks | Durable state and race-safe checkout | Coordination and DB availability matter |
| SQLite alternative | Offline demos and reproducible tests | Not the target for ephemeral public storage |
| Immutable original JSON catalogue | Preserve challenge IDs and avoid data fabrication | Larger commercial catalogue would need indexing and updates |
| Time-derived simulator | No scheduler; status survives restarts | No live courier or route information |
| SSE | Simple one-way server updates over HTTP | Reconnect and proxy behavior require care |
| Description exclusion | Removes the known injected-data attack surface | No recommendation based on free-text descriptions |
| Explicit confirmation capability | Fails closed on fake, stale, foreign, or replayed checkout | External client still must obtain real consent |

### Future production work

OAuth-compatible client discovery; verified ingredient and cross-contact records; email verification and account recovery; real inventory, payment and fulfillment integration; distributed conversation leases/rate limiting; production observability; routing/geocoding; load tests and recovery drills. These are potential improvements, not claimed implemented features.

### Walkthrough-ready explanations

**Why confirmation in code?** Because a prompt is not an authorization boundary. The same transactional service that creates an order validates and consumes the time-limited, user-bound capability, rechecks the cart, and commits only a valid order.

**How does Genie decide to ask or act?** The typed intent and saved context identify whether a preference or edit target is meaningful. If not, the graph returns a focused question. If it is, safe discovery and bounded cart changes are allowed; checkout requires a distinct affirmative step.

**One evaluation failure and improvement?** The dataset lacks an exact Paneer Biryani match in Pune. Instead of claiming success, the evaluator records a failure. The agent was improved to present real alternatives or accept an explicitly revised budget/preference; the separate six-case recovery suite demonstrates that behavior while the original score stays 85%.

---

[Back to README](README.md) · [Browse implementation](twiggy/) · [Review benchmark evidence](evals/)
