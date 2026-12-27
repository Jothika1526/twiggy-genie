# Competition walkthrough (about 4 minutes)

## 0:00–0:35 — What we built

“Twiggy Genie is a food-ordering agent accessible from any compatible MCP client or its own web chat. It uses the challenge's original six-city catalogue, with 120 restaurants and 3,000 dishes. Every user has their own profile, cart, and order history. The commerce backend—not the LLM—enforces the rules.”

Open the deployed frontend and signup or create a fresh Bengaluru demo profile with vegetarian diet, peanut allergy, and ₹500 default budget. Show the profile and the live cart. Keep your credentials out of the recording.

## 0:35–1:20 — Safe intent and multi-turn ordering

1. Type `under 300 without dairy`. Point out the clarification prompt and that the cart is still empty.
2. Type `South Indian`. Show the preview's total, ETA and dietary constraints; expand the visible tool-call trace.
3. Type `make it two`; if the new total exceeds budget, show the explicit budget-approval prompt. Decline if you prefer to keep one.
4. Review cart, then confirm with an explicit yes. Show the order in the order panel and status updates.

“The controller keeps the user's constraints, validates the whole cart, and never places an order simply because an LLM suggests it.”

## 1:20–2:00 — Impossible intent recovery

Create a fresh profile (Bengaluru, nonveg, peanut allergy, budget ₹500). Type `order from Spice House 7, whatever they recommend`. This exact restaurant is not in the supplied dataset. Genie must not invent it. Show the genuine numbered alternative cards; click one. Show that option selection only adds and previews a meal. Then separately confirm. For an allergen trap, type `egg fried rice please` with an egg-allergic profile: alternatives must satisfy that profile.

## 2:00–2:45 — MCP and security

Open an external MCP client configured with the public `/mcp` URL and a fresh bearer token. List the eight tools. Search a veg/allergy-safe dish, add, preview. Try a fake confirmation ID (rejection); edit the cart and try an earlier preview ID (rejection). Re-preview and confirm only after showing the exact cart. Explain that the server atomically checks identity, fingerprint, expiry, one-time use and immutable prices. Direct MCP callers are responsible for obtaining genuine human approval before using a valid preview ID. The high-value confirmation protocol requires an additional challenge above ₹2,000.

## 2:45–3:25 — Bonus features

- Voice: select English or Hindi and speak a Hinglish food request; recognition inserts it into chat for review before sending. Browser permission/support is required.
- Shared group: start a group link; sign in as a separate friend in the same city and add a compatible dish. The host sees the new cart and must confirm independently.
- Show the time-of-day/weather suggestion button. If `ENABLE_WEATHER=true` and provider access works, show city-level weather attribution. Otherwise the app honestly falls back to the time-of-day recommendation.
- Show live order status as the simulator advances, and mention remembered preferences/repeat order.

## 3:25–4:00 — Evidence and engineering

Open `evals/results.json`, `evals/live_results.json`, `evals/recovery_results.json`, and the README. State the exact independently measured figures: **34/40 original intents (85%)** both offline and with live Groq/Gemini (`0` constraint violations in both), **6/6 separate conversational recoveries**, **23/23 integration + 4/4 component tests**, and **9/9 adversarial security checks**. Explain the six originals cannot be fulfilled as specified by the dataset. Do not present these as 100% on the original suite. Point to CI, Docker setup, typed MCP schemas, state isolation, rate limits and confirmation guardrails.

## Likely questions

- Why code-side confirmation? A language model may hallucinate, be manipulated, or skip a prompt. Database state makes old, foreign, missing, expired or reused IDs unusable; atomic commit makes duplicate concurrent placement impossible in the tested service.
- How does Genie decide whether to ask or act? It needs a meaningful specific preference or an explicit browse request. Missing context is retained and a question asked. Unavailable requests get real alternatives with a separate selection and confirmation. Strong constraints cannot be loosened silently.
- What changed after an eval failure? The original 10 paneer biryanis request in Pune has no exact match. v1 just returned a generic question. v2 retains quantity/constraints, asks for revised budget/meal preference, offers real options once feasible, requires a choice and extra approval above ₹2,000; the exact original remains an honest miss.
- Why SQLite? Reproducible single-worker challenge demo requiring no database credentials, with transactions and persistent volume. The production path is PostgreSQL, distributed locking/rate limiting, verified address geocoding and operational monitoring.
- Why no actual allergy guarantee? The challenge data has declared allergens, not cross-contact or ingredient verification. Unknown allergies fail closed; real food delivery would need verified kitchen-level information.

Do not claim the hosted endpoint, actual provider calls or CI run until verified on your accounts. Rehearse once with the actual browser and deployed MCP client.
