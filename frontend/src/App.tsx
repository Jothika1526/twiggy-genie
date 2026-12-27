import { useCallback, useEffect, useRef, useState } from 'react';
import { apiFetch, readSSE } from './api';
import { AuthView } from './components/AuthView';
import { ChatPanel } from './components/ChatPanel';
import { GroupDialog } from './components/GroupDialog';
import { LandingView } from './components/LandingView';
import { McpModal } from './components/McpModal';
import { ProfileDialog } from './components/ProfileDialog';
import { Sidebar } from './components/Sidebar';
import {
  Cart,
  ChatFinalEvent,
  ChatMessage,
  Order,
  Profile,
  RecommendationContext,
} from './types';

const EMPTY_CART: Cart = {
  items: [],
  total: 0,
  currency: 'INR',
  eta_minutes: 0,
  budget: 500,
  default_budget: 500,
  extra_allergens: [],
  request_diet: null,
  max_eta_minutes: null,
};

type StreamEvent =
  | { type: 'tool_start'; tool: string }
  | { type: 'tool_end'; tool: string; ok: boolean }
  | { type: 'text_delta'; text: string }
  | { type: 'error'; message: string }
  | ChatFinalEvent;

let msgSeq = 1;
const nextId = () => `m-${msgSeq++}`;

export function App() {
  const [token, setToken] = useState<string | null>(() => sessionStorage.getItem('twiggy_token'));
  const [profile, setProfile] = useState<Profile | null>(null);
  const [cart, setCart] = useState<Cart>(EMPTY_CART);
  const [orders, setOrders] = useState<Order[]>([]);
  const [messages, setMessages] = useState<ChatMessage[]>([]);
  const [busy, setBusy] = useState(false);
  const [weatherBusy, setWeatherBusy] = useState(false);
  const [showSuggestions, setShowSuggestions] = useState(true);
  const [speakEnabled, setSpeakEnabled] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const [groupOpen, setGroupOpen] = useState(false);
  const [mcpOpen, setMcpOpen] = useState(false);
  const [authModal, setAuthModal] = useState<{ open: boolean; mode: 'signin' | 'signup' }>({
    open: false,
    mode: 'signup',
  });
  const [pendingPrompt, setPendingPrompt] = useState<string | null>(null);
  const [groupInvite, setGroupInvite] = useState<string | null>(() =>
    new URL(window.location.href).searchParams.get('group'),
  );

  const generationRef = useRef(0);
  const trackingRef = useRef<Map<string, AbortController>>(new Map());
  const tokenRef = useRef<string | null>(token);
  tokenRef.current = token;

  const appendNote = useCallback((text: string) => {
    setMessages((prev) => [...prev, { id: nextId(), role: 'bot', text }]);
  }, []);

  const stopTracking = useCallback(() => {
    for (const ctrl of trackingRef.current.values()) ctrl.abort();
    trackingRef.current.clear();
  }, []);

  const refresh = useCallback(async (activeToken?: string | null) => {
    const t = activeToken ?? tokenRef.current;
    if (!t) return;
    const [nextCart, nextOrders] = await Promise.all([
      apiFetch<Cart>('/api/cart', t),
      apiFetch<Order[]>('/api/orders', t),
    ]);
    setCart(nextCart);
    setOrders(nextOrders);
  }, []);

  const watchOrder = useCallback(
    async (orderId: string, activeToken: string, gen: number) => {
      if (trackingRef.current.has(orderId)) return;
      const controller = new AbortController();
      trackingRef.current.set(orderId, controller);
      let lastStatus: string | null = null;
      try {
        const res = await fetch(`/api/orders/${orderId}/events`, {
          headers: { Authorization: `Bearer ${activeToken}` },
          signal: controller.signal,
        });
        await readSSE<Order>(res, (order) => {
          if (generationRef.current !== gen) return;
          if (lastStatus && lastStatus !== order.status) {
            appendNote(`Order #${orderId.slice(-8)}: ${order.status.replaceAll('_', ' ').toLowerCase()}.`);
          }
          lastStatus = order.status;
          void refresh(activeToken).catch(() => {});
        });
      } catch {
        // stream aborted on signout or unmount
      } finally {
        trackingRef.current.delete(orderId);
      }
    },
    [appendNote, refresh],
  );

  useEffect(() => {
    if (!token || !profile) return;
    const gen = generationRef.current;
    for (const order of orders) {
      if (!['DELIVERED', 'CANCELLED'].includes(order.status) && !trackingRef.current.has(order.order_id)) {
        void watchOrder(order.order_id, token, gen);
      }
    }
  }, [orders, token, profile, watchOrder]);

  const clearGroupParam = useCallback(() => {
    const url = new URL(window.location.href);
    if (url.searchParams.has('group')) {
      url.searchParams.delete('group');
      window.history.replaceState({}, '', `${url.pathname}${url.search}${url.hash}`);
    }
  }, []);

  const signout = useCallback(() => {
    const current = tokenRef.current;
    if (current) {
      fetch('/api/logout', {
        method: 'POST',
        headers: { Authorization: `Bearer ${current}` },
      }).catch(() => {});
    }
    generationRef.current += 1;
    stopTracking();
    if ('speechSynthesis' in window) window.speechSynthesis.cancel();
    sessionStorage.removeItem('twiggy_token');
    setToken(null);
    setProfile(null);
    setCart(EMPTY_CART);
    setOrders([]);
    setMessages([]);
    setPendingPrompt(null);
    setBusy(false);
    setGroupOpen(false);
    setProfileOpen(false);
    setGroupInvite(null);
    clearGroupParam();
  }, [stopTracking, clearGroupParam]);

  const enter = useCallback(
    async (newToken: string) => {
      const p = await apiFetch<Profile>('/api/profile', newToken);
      sessionStorage.setItem('twiggy_token', newToken);
      setToken(newToken);
      setProfile(p);
      setShowSuggestions(true);
      setMessages([
        {
          id: nextId(),
          role: 'bot',
          text: "Hi! I'm Genie. Tell me what you're craving, and I'll find a meal that respects your preferences.",
        },
      ]);
      await refresh(newToken);
      const urlInvite = new URL(window.location.href).searchParams.get('group');
      if (urlInvite) {
        setGroupInvite(urlInvite);
        setGroupOpen(true);
        clearGroupParam();
      }
    },
    [refresh, clearGroupParam],
  );

  useEffect(() => {
    if (token && !profile) {
      void enter(token).catch(signout);
    }
    return stopTracking;
  }, []);

  const sendMessage = useCallback(
    async (text: string) => {
      const currentToken = tokenRef.current;
      if (!text.trim() || busy || !currentToken) return;
      const gen = generationRef.current;
      setBusy(true);
      setShowSuggestions(false);

      const userMsgId = nextId();
      const botMsgId = nextId();
      const traceLines: string[] = [];
      let streamedText = '';

      setMessages((prev) => [
        ...prev.map((m) => (m.active ? { ...m, active: false } : m)),
        { id: userMsgId, role: 'user', text },
        { id: botMsgId, role: 'bot', text: '', trace: { summary: 'Genie is working…', items: [] } },
      ]);

      try {
        const res = await fetch('/api/chat/stream', {
          method: 'POST',
          headers: {
            'Content-Type': 'application/json',
            Authorization: `Bearer ${currentToken}`,
          },
          body: JSON.stringify({ message: text }),
        });

        await readSSE<StreamEvent>(res, (event) => {
          if (generationRef.current !== gen) return;
          if (event.type === 'tool_start') {
            traceLines.push(`→ ${event.tool}`);
            setMessages((prev) =>
              prev.map((m) =>
                m.id === botMsgId
                  ? { ...m, trace: { summary: 'Genie is working…', items: [...traceLines] } }
                  : m,
              ),
            );
          } else if (event.type === 'tool_end') {
            traceLines.push(`${event.ok ? '✓' : '!'} ${event.tool}`);
            setMessages((prev) =>
              prev.map((m) =>
                m.id === botMsgId
                  ? { ...m, trace: { summary: 'Genie is working…', items: [...traceLines] } }
                  : m,
              ),
            );
          } else if (event.type === 'text_delta') {
            streamedText += event.text;
            setMessages((prev) =>
              prev.map((m) => (m.id === botMsgId ? { ...m, text: streamedText } : m)),
            );
          } else if (event.type === 'final') {
            const summary = `${event.trace.length} tool calls · ${event.usage.provider}`;
            const needsConfirm = ['preview', 'high_total', 'budget_approval'].includes(event.outcome);
            setMessages((prev) =>
              prev.map((m) =>
                m.id === botMsgId
                  ? {
                      ...m,
                      text: event.reply,
                      trace: { summary, items: [...traceLines] },
                      options: event.options?.length ? event.options : undefined,
                      confirmation: needsConfirm
                        ? {
                            outcome: event.outcome as 'preview' | 'high_total' | 'budget_approval',
                            cartTotal: event.cart.total,
                          }
                        : undefined,
                      active: Boolean(event.options?.length) || needsConfirm,
                    }
                  : m,
              ),
            );
            setCart(event.cart);
            if (speakEnabled && 'speechSynthesis' in window) {
              const speech = new SpeechSynthesisUtterance(event.reply);
              speech.lang = /[\u0900-\u097F]/.test(event.reply) ? 'hi-IN' : 'en-IN';
              window.speechSynthesis.speak(speech);
            }
            if (event.order) {
              void refresh(currentToken).catch(() => {});
            }
          } else if (event.type === 'error') {
            throw new Error(event.message);
          }
        });
      } catch (err) {
        if (generationRef.current === gen) {
          const message = err instanceof Error ? err.message : 'Request failed';
          setMessages((prev) =>
            prev.map((m) => (m.id === botMsgId ? { ...m, text: message } : m)),
          );
        }
      } finally {
        if (generationRef.current === gen) setBusy(false);
      }
    },
    [busy, refresh, speakEnabled],
  );

  // Fire a prompt entered on the landing page right after the user signs up or logs in
  useEffect(() => {
    if (profile && token && pendingPrompt && !busy) {
      const prompt = pendingPrompt;
      setPendingPrompt(null);
      void sendMessage(prompt);
    }
  }, [profile, token, pendingPrompt, busy, sendMessage]);

  const requireAuth = (initialPrompt?: string, mode: 'signin' | 'signup' = 'signup') => {
    if (initialPrompt) setPendingPrompt(initialPrompt);
    setAuthModal({ open: true, mode });
  };

  const handleEditCart = async (dishId: string, quantity: number) => {
    if (busy || !token) return;
    try {
      const updated = await apiFetch<Cart>('/api/cart', token, {
        method: 'POST',
        body: JSON.stringify({ dish_id: dishId, quantity, operation: 'set' }),
      });
      setCart(updated);
      setMessages((prev) => prev.map((m) => (m.active ? { ...m, active: false } : m)));
      appendNote('Cart updated. Review the new total before ordering.');
    } catch (err) {
      appendNote(err instanceof Error ? err.message : 'Could not update cart');
    }
  };

  const handleCancelOrder = async (orderId: string) => {
    if (!token) return;
    try {
      const cancelled = await apiFetch<Order>(`/api/orders/${orderId}/cancel`, token, {
        method: 'POST',
      });
      appendNote(`Order #${orderId.slice(-8)} cancelled (${cancelled.status}).`);
      await refresh(token);
    } catch (err) {
      appendNote(err instanceof Error ? err.message : 'Could not cancel order');
      await refresh(token).catch(() => {});
    }
  };

  const handleOpenGroup = async () => {
    if (!token) return;
    try {
      if (!groupInvite) {
        const res = await apiFetch<{ invite: string }>('/api/groups', token, { method: 'POST' });
        setGroupInvite(res.invite);
      }
      setGroupOpen(true);
    } catch (err) {
      appendNote(err instanceof Error ? err.message : 'Could not start group order');
    }
  };

  const handleWeather = async () => {
    if (!token || busy) return;
    setWeatherBusy(true);
    try {
      const c = await apiFetch<RecommendationContext>('/api/context?weather=true', token);
      const w = c.weather;
      const contextLabel = c.context[0].toLowerCase() + c.context.slice(1);
      appendNote(
        w.status === 'available'
          ? `${c.context} · ${w.temperature_c}°C in ${c.city} (Open-Meteo city-centre estimate).`
          : `Live weather not available; suggesting food for ${contextLabel}.`,
      );
      await sendMessage(c.suggestion);
    } catch (err) {
      appendNote(err instanceof Error ? err.message : 'Could not fetch suggestions');
    } finally {
      setWeatherBusy(false);
    }
  };

  return (
    <>
      <header className="site-header">
        <div className="header-inner">
          <div className="brand">
            <span className="logo">T</span>
            <div>
              <b>
                Twiggy<span> Genie</span>
              </b>
              <small>SAFE AI ORDERING · MCP</small>
            </div>
          </div>

          {!profile ? (
            <>
              <nav className="nav-links" aria-label="Primary navigation">
                <a href="#explore">Explore</a>
                <a href="#safety">Safety</a>
                <button type="button" className="nav-link-btn" onClick={() => setMcpOpen(true)}>
                  MCP Docs
                </button>
              </nav>
              <div className="top-actions">
                <button
                  type="button"
                  className="ghost-btn"
                  onClick={() => setAuthModal({ open: true, mode: 'signin' })}
                >
                  Sign in
                </button>
                <button
                  type="button"
                  className="primary header-cta"
                  onClick={() => setAuthModal({ open: true, mode: 'signup' })}
                >
                  Get started
                </button>
              </div>
            </>
          ) : (
            <div className="top-actions">
              <button type="button" className="secondary" onClick={() => setMcpOpen(true)}>
                MCP
              </button>
              <button id="profileBtn" type="button" className="secondary" onClick={() => setProfileOpen(true)}>
                Profile
              </button>
              <button id="logout" type="button" className="secondary" onClick={signout}>
                Sign out
              </button>
            </div>
          )}
        </div>
      </header>

      {!profile || !token ? (
        <LandingView
          onLaunchPrompt={(prompt) => requireAuth(prompt, 'signup')}
          onStartGroup={() => requireAuth(undefined, 'signup')}
          onOpenAuth={(mode) => requireAuth(undefined, mode)}
          onOpenMcp={() => setMcpOpen(true)}
        />
      ) : (
        <>
          <main id="workspace" className="workspace">
            <ChatPanel
              profile={profile}
              messages={messages}
              busy={busy}
              showSuggestions={showSuggestions}
              speakEnabled={speakEnabled}
              onToggleSpeak={setSpeakEnabled}
              onSend={(txt) => void sendMessage(txt)}
              onSystemNote={appendNote}
            />
            <Sidebar
              cart={cart}
              orders={orders}
              busy={busy}
              groupInvite={groupInvite}
              weatherBusy={weatherBusy}
              onEditCart={(id, q) => void handleEditCart(id, q)}
              onReview={() => void sendMessage('review my cart')}
              onOpenGroup={() => void handleOpenGroup()}
              onWeather={() => void handleWeather()}
              onCancelOrder={(id) => void handleCancelOrder(id)}
            />
          </main>

          <GroupDialog
            open={groupOpen}
            invite={groupInvite}
            token={token}
            onClose={() => {
              setGroupOpen(false);
              void refresh(token).catch(() => {});
            }}
            onChanged={() => void refresh(token).catch(() => {})}
          />

          <ProfileDialog
            open={profileOpen}
            profile={profile}
            token={token}
            onClose={() => setProfileOpen(false)}
            onSaved={(updated) => {
              setProfile(updated);
              setProfileOpen(false);
              setMessages((prev) => prev.map((m) => (m.active ? { ...m, active: false } : m)));
              void refresh(token).catch(() => {});
              appendNote('Profile saved. Your cart and confirmation have been reset.');
            }}
          />
        </>
      )}

      <AuthView
        open={authModal.open}
        initialMode={authModal.mode}
        onCancel={() => {
          setPendingPrompt(null);
          setAuthModal((prev) => ({ ...prev, open: false }));
        }}
        onAuthenticated={async (newToken) => {
          await enter(newToken);
          setAuthModal((prev) => ({ ...prev, open: false }));
        }}
      />

      <McpModal open={mcpOpen} onClose={() => setMcpOpen(false)} />
    </>
  );
}
