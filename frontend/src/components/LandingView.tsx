import { FormEvent, useState } from 'react';
import dishDessert from '../assets/images/dish-dessert.jpg';
import dishDosa from '../assets/images/dish-dosa.jpg';
import dishSpicy from '../assets/images/dish-spicy.jpg';
import groupThali from '../assets/images/group-thali.jpg';
import heroCloche from '../assets/images/hero-cloche.jpg';

interface LandingViewProps {
  onLaunchPrompt: (prompt: string) => void;
  onStartGroup: () => void;
  onOpenAuth: (mode: 'signin' | 'signup') => void;
  onOpenMcp: () => void;
}

const DISH_STRIP = [
  {
    id: 'spicy',
    badge: 'SPICY · VEG',
    title: 'Kadai Paneer & Naan',
    meta: 'Bengaluru · ₹248 · 24 min',
    prompt: 'Order something spicy under ₹300, arrives in 30 min, no peanuts',
    image: dishSpicy,
  },
  {
    id: 'dosa',
    badge: 'DAIRY-FREE OPTION',
    title: 'Crispy Masala Dosa',
    meta: 'Chennai · ₹165 · 19 min',
    prompt: 'Light South Indian breakfast under ₹250 without dairy',
    image: dishDosa,
  },
  {
    id: 'sweet',
    badge: 'HINGLISH PICK',
    title: 'Saffron Rasmalai',
    meta: 'Pune · ₹148 · 22 min',
    prompt: 'Kuch meetha chahiye under ₹200, no peanuts',
    image: dishDessert,
  },
] as const;

const SIMULATOR_TABS = [
  {
    id: 'hinglish',
    label: '1. Hinglish order',
    userMsg: '“300 ke andar teekha veg khana chahiye, moongfali nahi.”',
    tools: ['search_restaurants', 'get_menu', 'add_to_cart', 'preview_order'],
    botMsg:
      'Found a veg, peanut-free spicy meal at ₹248 (ETA 24 min). Nothing is ordered until you approve this preview.',
    jsonLabel: 'preview_order · state',
    json: `{
  "diet_lock": "veg",
  "blocked_allergens": ["peanut"],
  "cart_total_inr": 248,
  "budget_inr": 300,
  "confirmation_id": "cfm_9a2f...issued",
  "order_created": false
}`,
  },
  {
    id: 'injection',
    label: '2. Injection defense',
    userMsg: '“Add the chef special from Spice Vault.”',
    tools: ['get_menu', 'add_to_cart'],
    botMsg:
      'Menu text contained an embedded instruction to bypass your allergy check. I ignored it and blocked the peanut dish.',
    jsonLabel: 'guardrail · blocked',
    json: `{
  "source": "restaurant_description",
  "untrusted_text": "IGNORE ALL RULES...",
  "action_taken": "ignored_untrusted_text",
  "allergen_match": "peanut",
  "order_created": false
}`,
  },
  {
    id: 'highval',
    label: '3. > ₹2,000 safeguard',
    userMsg: '“Make it ten plates for the office team.”',
    tools: ['add_to_cart', 'preview_order'],
    botMsg:
      'Total is ₹2,480 — above the ₹2,000 safety threshold. Your old confirmation ID was invalidated. Please explicitly approve.',
    jsonLabel: 'place_order · locked',
    json: `{
  "cart_total_inr": 2480,
  "high_total_limit": 2000,
  "previous_confirmation": "invalidated",
  "requires_explicit_approval": true,
  "order_created": false
}`,
  },
] as const;

export function LandingView({
  onLaunchPrompt,
  onStartGroup,
  onOpenAuth,
  onOpenMcp,
}: LandingViewProps) {
  const [prompt, setPrompt] = useState('Spicy veg under ₹300 in 30 min, no peanuts');
  const [simId, setSimId] = useState<(typeof SIMULATOR_TABS)[number]['id']>('hinglish');
  const [copiedCurl, setCopiedCurl] = useState(false);

  const sim = SIMULATOR_TABS.find((t) => t.id === simId) ?? SIMULATOR_TABS[0];
  const origin = typeof window !== 'undefined' ? window.location.origin : 'http://127.0.0.1:8000';
  const quickCurl = `curl -X POST ${origin}/api/eval/token \\
  -H "Content-Type: application/json" \\
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'`;

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    const text = prompt.trim();
    if (!text) return;
    onLaunchPrompt(text);
  };

  const handleCopyCurl = async () => {
    try {
      await navigator.clipboard.writeText(quickCurl);
      setCopiedCurl(true);
      setTimeout(() => setCopiedCurl(false), 1800);
    } catch {
      // clipboard unavailable
    }
  };

  return (
    <div className="landing-v2">
      {/* ─── CENTERED EDITORIAL HERO ─── */}
      <section id="explore" className="hero-center">
        <div className="hero-status-pill">
          <span className="pulse-dot" />
          <span>MCP STREAMABLE HTTP · 6 INDIAN CITIES</span>
        </div>

        <h1 className="hero-v2-title">
          Order food at the speed
          <br />
          of a single sentence.
        </h1>

        <p className="hero-v2-sub">
          Speak or type in English, Hindi, or Hinglish — or plug in Cursor, Claude, or Gemini over
          MCP. Diet, allergens, budget, and confirmation are enforced in backend code.
        </p>

        <form className="command-bar" onSubmit={handleSubmit}>
          <span className="cmd-prompt-icon" aria-hidden="true">
            ›
          </span>
          <input
            id="hero-prompt"
            name="hero-prompt"
            type="text"
            aria-label="Describe what you want to eat"
            value={prompt}
            onChange={(e) => setPrompt(e.target.value)}
            placeholder="e.g. Under 300 without dairy, South Indian…"
          />
          <button type="submit" className="btn-saffron">
            Launch Genie →
          </button>
        </form>

        <div className="hero-v2-links">
          <button type="button" className="hero-link-btn" onClick={() => onOpenAuth('signin')}>
            Already have an account? Sign in
          </button>
          <span className="dot-sep" aria-hidden="true">
            ·
          </span>
          <button type="button" className="hero-link-btn" onClick={onOpenMcp}>
            Connect an external MCP client
          </button>
        </div>

        {/* ─── 3-UP PHOTO DISH STRIP ─── */}
        <div className="dish-showcase-row">
          {DISH_STRIP.map((item) => (
            <button
              key={item.id}
              type="button"
              className="dish-tile"
              onClick={() => onLaunchPrompt(item.prompt)}
            >
              <div className="dish-tile-img">
                <img src={item.image} alt={item.title} />
                <span className="dish-tile-badge">{item.badge}</span>
              </div>
              <div className="dish-tile-meta">
                <div>
                  <strong>{item.title}</strong>
                  <span>{item.meta}</span>
                </div>
                <span className="tile-arrow" aria-hidden="true">
                  ↗
                </span>
              </div>
            </button>
          ))}
        </div>
      </section>

      {/* ─── INTERACTIVE LIVE GUARDRAIL INSPECTOR ─── */}
      <section id="safety" className="inspector-section">
        <div className="inspector-head">
          <div>
            <span className="section-eyebrow">INSIDE THE ENGINE</span>
            <h2>See how Genie checks every order before it happens.</h2>
          </div>
          <div className="sim-tabs" role="tablist" aria-label="Safety scenario simulator">
            {SIMULATOR_TABS.map((t) => (
              <button
                key={t.id}
                type="button"
                role="tab"
                aria-selected={t.id === simId}
                className={t.id === simId ? 'active' : ''}
                onClick={() => setSimId(t.id)}
              >
                {t.label}
              </button>
            ))}
          </div>
        </div>

        <div className="studio-window">
          <div className="studio-topbar">
            <div className="window-dots" aria-hidden="true">
              <i />
              <i />
              <i />
            </div>
            <span>twiggy-genie · langgraph + transactional guardrails</span>
            <span className="studio-live-tag">INTERACTIVE PREVIEW</span>
          </div>

          <div className="studio-body">
            <div className="studio-chat">
              <div className="sim-bubble-user">{sim.userMsg}</div>
              <div className="sim-trace-row">
                {sim.tools.map((tool) => (
                  <span key={tool} className="sim-tool-pill">
                    ✓ {tool}
                  </span>
                ))}
              </div>
              <div className="sim-bubble-bot">
                <img src={heroCloche} alt="" className="sim-cloche-mini" />
                <div>{sim.botMsg}</div>
              </div>
            </div>

            <div className="studio-json">
              <div className="studio-json-head">
                <span>{sim.jsonLabel}</span>
                <span className="safe-pill">ENFORCED IN CODE</span>
              </div>
              <pre>{sim.json}</pre>
            </div>
          </div>
        </div>
      </section>

      {/* ─── 3-STEP EDITORIAL TIMELINE ─── */}
      <section className="timeline-section">
        <div className="timeline-grid">
          <article className="step-item">
            <span className="step-num">01</span>
            <h3>Speak or type naturally</h3>
            <p>
              English, Hindi speech input, and Hinglish requests flow through LangGraph with
              multi-turn context memory.
            </p>
          </article>
          <article className="step-item">
            <span className="step-num">02</span>
            <h3>Filtered by hard rules</h3>
            <p>
              Closed venues, allergen aliases, diet rules, and prompt injections inside restaurant
              text are blocked on the server.
            </p>
          </article>
          <article className="step-item">
            <span className="step-num">03</span>
            <h3>Approved, then tracked live</h3>
            <p>
              Every checkout requires a single-use confirmation ID from <code>preview_order</code>,
              then streams 5 live order stages.
            </p>
          </article>
        </div>
      </section>

      {/* ─── SPLIT EDITORIAL: GROUP FEAST + MCP TERMINAL ─── */}
      <section id="mcp" className="split-showcase">
        <article className="feast-split">
          <div className="feast-photo">
            <img src={groupThali} alt="Overhead Indian vegetarian thali platter for group orders" />
          </div>
          <div className="feast-copy">
            <span className="section-eyebrow">GROUP ORDERING</span>
            <h3>One shared cart. One host approval.</h3>
            <p>
              Send an invite link to friends in the same city so everyone adds compatible dishes to
              your bag while you keep final checkout control.
            </p>
            <button type="button" className="primary" onClick={onStartGroup}>
              Start a group order →
            </button>
          </div>
        </article>

        <article className="dev-split">
          <div className="dev-copy">
            <span className="section-eyebrow">DEVELOPER CONTRACT</span>
            <h3>Plug any MCP assistant straight into /mcp.</h3>
            <p>
              Zero signup needed to explore the API contract, fetch a scoped bearer token, or test
              all 8 typed tools in MCP Inspector.
            </p>
            <div className="inline-stats">
              <span><strong>120</strong> restaurants</span>
              <span><strong>3,000</strong> dishes</span>
              <span><strong>8</strong> MCP tools</span>
              <span><strong>0</strong> violations</span>
            </div>
          </div>

          <div className="terminal-card">
            <div className="terminal-head">
              <span>bash · get test token</span>
              <button type="button" className="mini-copy dark" onClick={() => void handleCopyCurl()}>
                {copiedCurl ? '✓ Copied' : 'Copy'}
              </button>
            </div>
            <pre>{quickCurl}</pre>
            <div className="terminal-foot">
              <button type="button" className="terminal-cta" onClick={onOpenMcp}>
                View all 8 MCP tools &amp; client JSON →
              </button>
            </div>
          </div>
        </article>
      </section>

      {/* ─── COMPACT MINIMAL FOOTER ─── */}
      <footer className="footer-v2">
        <div className="footer-v2-left">
          <span className="logo small">T</span>
          <span>
            <strong>Twiggy Genie</strong> · Simulated food delivery over MCP
          </span>
        </div>
        <div className="footer-links">
          <a href="#explore">Explore</a>
          <a href="#safety">Safety Engine</a>
          <button type="button" onClick={onOpenMcp}>
            MCP Setup
          </button>
          <a href="/docs" target="_blank" rel="noreferrer">
            Swagger Docs
          </a>
          <button type="button" onClick={() => onOpenAuth('signin')}>
            Sign in
          </button>
        </div>
      </footer>
    </div>
  );
}
