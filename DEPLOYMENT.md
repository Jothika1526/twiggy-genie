# Deployment and submission checklist

## Local or Docker

Start using `run.py` (see README), or copy `.env.example` to `.env` and set `HOST=0.0.0.0` for Docker. The Compose configuration publishes port 8000 and stores data in a named persistent volume.

```bash
docker compose up --build -d
docker compose logs -f twiggy
```

Local test endpoint: `http://127.0.0.1:8000/mcp`.

## Public HTTPS

Use any host supporting Docker or Python 3.12, one long-running process, a persistent disk, HTTPS, and streaming HTTP responses. Deploy the code, set private environment variables on the hosting dashboard, mount a persistent writable volume at `/data` (or set `TWIGGY_DB` to another persistent location), expose port 8000 or the platform-provided `PORT`, and use one worker. The container runs as an unprivileged user; ensure the persistent volume is writable by that user.

Required public environment values (substitute your actual hostname and keys):

```dotenv
HOST=0.0.0.0
PORT=8000
DATABASE_URL=postgresql://...
TWIGGY_DB=/data/twiggy.sqlite3
ENABLE_EVAL_TOKENS=true
AGENT_MODE=auto
GROQ_MODEL=qwen/qwen3.8-27b
GEMINI_MODEL=gemini-3.5-flash-lite
MCP_ALLOWED_HOSTS=twiggy.example.com
MCP_ALLOWED_ORIGINS=https://twiggy.example.com
```

If your MCP Inspector/client sends an Origin header, add its trusted origin explicitly, e.g. the Inspector's local origin; do not allow arbitrary origins. If your host forwards a different Host header, configure it deliberately. Do not disable DNS-rebinding protection. Some reverse proxies buffer SSE; disable response buffering and allow a sufficiently long request timeout. Set secrets separately; `.env` should never enter Git or container image. The app includes configurable per-IP/per-token limits and request body bounds, but also configure ingress limits and private access logs for bearer/capability URLs. Keep a single worker for the bundled SQLite and in-memory limiter. Enable `ENABLE_WEATHER=true` only if the hosting rules and provider terms permit the optional live non-commercial forecast request.

Post-deploy tests:

1. Visit `https://YOUR-HOST/api/health`; verify 120 restaurants and 3000 dishes.
2. Create a fresh eval token with the JSON contract.
3. Initialize an external client with `https://YOUR-HOST/mcp` and `Authorization: Bearer ...`.
4. List all eight tools; call search, menu and cart; check invalid confirmation rejection.
5. Open the frontend over HTTPS; test signup, cart preview, yes, order status, group link, and browser voice permission.
6. Run `python evals/run_evals.py --base-url https://YOUR-HOST --output evals/deployed_results.json`.
7. Run a separate live-LLM evaluation and honestly update the README if results differ.
8. Run `python tests/test_system.py`, `python tests/test_components.py`, and `python evals/recovery_eval.py` locally. After pushing, confirm the GitHub Actions workflow succeeds. Keep the supplemental recovery results separate from the original strict score.

## Create a new public GitHub repository

The brief requires a public repository created after unlock. From the extracted folder, after checking `.env` is ignored and no private keys or local DB files are tracked:

```bash
git init -b main
git add .
git status --short
git commit -m "Build Twiggy Genie commerce MCP and AI agent"
```

Create a new **public** repository in your GitHub account and use the remote URL it gives you. For example:

```bash
git remote add origin https://github.com/YOUR-USERNAME/twiggy-genie.git
git push -u origin main
```

Verify the repository works for a logged-out viewer. Add the actual public frontend and `/mcp` URLs, tested MCP-client configuration, and actual live eval results to README. Repository and deployment creation need account access; this ZIP contains the implementation and configuration but does not pretend a remote repository has been published.

## Walkthrough answers

- **Why is confirmation in code?** A prompt can be ignored or injected. The database enforces a one-time, authenticated, expiring ID bound to the precise cart and checks safety again in the same transaction as order creation.
- **How does the agent choose ask vs act?** A typed plan distinguishes explicit constraints, edit actions, and ambiguity. Missing dish/preferences or unclear target triggers one clarifying question. Safe search and cart mutation can occur with a specific request, but checkout is controlled by exact affirmative confirmation, and higher budgets/high totals have additional approval gates.
- **One eval failure and what changed:** The Pune request for 10 paneer biryanis cannot match the actual catalogue. Rather than fabricating food or exceeding budget, the controller returns an alternative question. Additional high-total integration tests verify the >₹2,000 behavior using an available safe dish. The strict intent remains a failure. See `evals/FAILURE_ANALYSIS.md` for all cases.
