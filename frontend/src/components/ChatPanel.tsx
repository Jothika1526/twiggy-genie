import { FormEvent, useEffect, useMemo, useRef, useState } from 'react';
import heroCloche from '../assets/images/hero-cloche.jpg';
import { ChatMessage, Profile } from '../types';

interface SpeechRecognitionResultEvent {
  results: ArrayLike<{ 0: { transcript: string } }>;
}

interface SpeechRecognitionErrorEvent {
  error?: string;
}

interface SpeechRecognitionInstance {
  lang: string;
  interimResults?: boolean;
  maxAlternatives?: number;
  onresult: ((e: SpeechRecognitionResultEvent) => void) | null;
  onerror: ((e: SpeechRecognitionErrorEvent) => void) | null;
  onend: (() => void) | null;
  start: () => void;
  stop: () => void;
}

interface SpeechWindow extends Window {
  SpeechRecognition?: new () => SpeechRecognitionInstance;
  webkitSpeechRecognition?: new () => SpeechRecognitionInstance;
}

interface ChatPanelProps {
  profile: Profile;
  messages: ChatMessage[];
  busy: boolean;
  showSuggestions: boolean;
  speakEnabled: boolean;
  onToggleSpeak: (enabled: boolean) => void;
  onSend: (text: string) => void;
  onSystemNote: (text: string) => void;
}

export function ChatPanel({
  profile,
  messages,
  busy,
  showSuggestions,
  speakEnabled,
  onToggleSpeak,
  onSend,
  onSystemNote,
}: ChatPanelProps) {
  const [input, setInput] = useState('');
  const [speechLang, setSpeechLang] = useState<'en-IN' | 'hi-IN'>('en-IN');
  const [listening, setListening] = useState(false);
  const recognitionRef = useRef<SpeechRecognitionInstance | null>(null);
  const messagesRef = useRef<HTMLDivElement>(null);
  const prevCountRef = useRef(messages.length);

  const mealLabel = useMemo(() => {
    const hour = Number(
      new Intl.DateTimeFormat('en-IN', {
        timeZone: 'Asia/Kolkata',
        hour: 'numeric',
        hourCycle: 'h23',
      }).format(new Date()),
    );
    return hour < 11 ? 'breakfast' : hour < 16 ? 'lunch' : hour < 19 ? 'snack' : 'dinner';
  }, []);

  useEffect(() => {
    const box = messagesRef.current;
    if (!box) return;
    const isNewMessage = messages.length > prevCountRef.current;
    prevCountRef.current = messages.length;
    const nearBottom = box.scrollHeight - box.scrollTop - box.clientHeight < 120;
    if (isNewMessage || nearBottom) {
      box.scrollTop = box.scrollHeight;
    }
  }, [messages]);

  useEffect(() => () => recognitionRef.current?.stop(), []);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!input.trim() || busy) return;
    const text = input;
    setInput('');
    onSend(text);
  };

  const handleVoice = () => {
    if (listening) {
      recognitionRef.current?.stop();
      setListening(false);
      return;
    }
    const win = window as SpeechWindow;
    const Recognition = win.SpeechRecognition || win.webkitSpeechRecognition;
    if (!Recognition) {
      onSystemNote('Voice input is not supported by this browser (use Chrome or Edge).');
      return;
    }
    const recognition = new Recognition();
    recognitionRef.current = recognition;
    recognition.lang = speechLang;
    recognition.interimResults = true;
    recognition.maxAlternatives = 1;
    let gotTranscript = false;
    let errorShown = false;
    recognition.onresult = (e) => {
      const transcript = Array.from(e.results)
        .map((r) => r[0].transcript)
        .join(' ')
        .trim();
      if (transcript) {
        gotTranscript = true;
        setInput(transcript);
      }
    };
    recognition.onerror = (e) => {
      setListening(false);
      errorShown = true;
      const code = e?.error || '';
      const messagesByCode: Record<string, string> = {
        'not-allowed':
          'Microphone permission denied. Click the lock/site icon in your browser address bar and allow Microphone.',
        'service-not-allowed':
          'Speech recognition is blocked by this browser. Try Google Chrome or Microsoft Edge.',
        'audio-capture':
          'No working microphone was detected. Check your Windows microphone input device.',
        'no-speech': 'No speech was heard. Click the mic and speak clearly right away.',
        network:
          'Speech recognition could not reach the browser speech service (Brave/extensions/firewall often block it — try Chrome or Edge).',
        'language-not-supported':
          'Selected speech language is not supported by this browser. Try switching to English.',
      };
      onSystemNote(
        messagesByCode[code] ||
          `Voice input unavailable (${code || 'unknown error'}). Try Chrome or Edge with microphone allowed.`,
      );
    };
    recognition.onend = () => {
      setListening(false);
      if (!gotTranscript && !errorShown) {
        onSystemNote('Voice stopped before any words were captured. Try speaking again.');
      }
    };
    setListening(true);
    try {
      recognition.start();
    } catch {
      setListening(false);
      onSystemNote('Voice input could not start (check microphone permission or try again).');
    }
  };

  const suggestions = [
    { label: 'Spicy under ₹300', prompt: 'Something spicy under ₹300' },
    { label: `Light ${mealLabel} under ₹250`, prompt: `Light ${mealLabel} under ₹250` },
    { label: 'Show cheaper options', prompt: 'Show cheaper options' },
    { label: '300 ke andar teekha veg', prompt: '300 ke andar teekha veg khana chahiye, moongfali nahi', hinglish: true },
  ];

  return (
    <section className="chat">
      <div className="chat-heading">
        <div className="chat-title-row">
          <div className="genie-avatar" aria-hidden="true">
            <img src={heroCloche} alt="" />
          </div>
          <div>
            <p className="eyebrow">AI FOOD COMPANION · LANGGRAPH + MCP</p>
            <h2>What are you craving?</h2>
          </div>
        </div>
        <div className="profile-pills">
          <span id="profileSummary" className="profile-chip">
            {profile.city} · {profile.diet} · ₹{profile.budget}
          </span>
          {profile.allergens.length > 0 && (
            <span className="allergy-chip">No {profile.allergens.join(', ')}</span>
          )}
        </div>
      </div>

      <div id="messages" ref={messagesRef} className="messages" aria-live="polite">
        {messages.map((m) => (
          <div key={m.id} className="msg-group">
            {m.trace && (
              <details className="trace">
                <summary>{m.trace.summary}</summary>
                <div className="trace-items">
                  {m.trace.items.map((line, i) => (
                    <span
                      key={i}
                      className={`trace-badge ${line.startsWith('✓') ? 'ok' : line.startsWith('!') ? 'err' : ''}`}
                    >
                      {line}
                    </span>
                  ))}
                </div>
              </details>
            )}

            <div className={`msg-row ${m.role}`}>
              {m.role === 'bot' && (
                <span className="bot-mini" aria-hidden="true">
                  G
                </span>
              )}
              <div className={`bubble ${m.role}`}>
                {m.text ? (
                  m.text
                ) : (
                  <span className="typing-dots" aria-label="Genie is thinking">
                    <i />
                    <i />
                    <i />
                  </span>
                )}
              </div>
            </div>

            {m.options && m.options.length > 0 && (
              <div className={`choice-list ${m.active ? 'active-action' : ''}`}>
                {m.options.map((o, i) => (
                  <article key={o.dish_id} className="choice-card">
                    <div className="choice-header">
                      <span className="choice-label">
                        {i === 0 ? '★ TOP PICK' : `OPTION ${i + 1}`}
                      </span>
                      <span className="choice-rating">{o.rating.toFixed(1)} ★</span>
                    </div>
                    <div className="choice-title-row">
                      <span
                        className={`diet-dot ${o.veg_type === 'egg' ? 'egg' : o.veg_type === 'nonveg' ? 'nonveg' : ''}`}
                        title={o.veg_type}
                      />
                      <strong>{o.name}</strong>
                    </div>
                    <small>{o.restaurant}</small>
                    <div className="choice-meta">
                      <span className="meta-pill price">₹{o.price}</span>
                      <span className="meta-pill">{o.eta_minutes} min</span>
                      <span className="meta-pill">{'🌶'.repeat(Math.min(5, Math.max(1, o.spice_level)))}</span>
                    </div>
                    <small>
                      {o.jain_friendly ? 'Jain-friendly · ' : ''}
                      Allergens: {o.allergens.length ? o.allergens.join(', ') : 'none listed'}
                    </small>
                    <button
                      type="button"
                      className="primary"
                      disabled={!m.active || busy}
                      onClick={() => onSend(`option ${i + 1}`)}
                    >
                      Choose option {i + 1} · ₹{o.total} total
                    </button>
                  </article>
                ))}
              </div>
            )}

            {m.confirmation && (
              <div className={`confirmation ${m.confirmation.outcome} ${m.active ? 'active-action' : ''}`}>
                <strong>
                  {m.confirmation.outcome === 'high_total'
                    ? '⚠ Extra approval required (> ₹2,000)'
                    : m.confirmation.outcome === 'budget_approval'
                      ? '⚠ Budget approval required'
                      : '✓ Review and confirm order'}
                </strong>
                <small>
                  {m.confirmation.outcome === 'preview'
                    ? `Current cart total ₹${m.confirmation.cartTotal} · No order placed until you confirm.`
                    : "Please verify the updated amount in Genie's reply before approving."}
                </small>
                <div className="confirmation-actions">
                  <button
                    type="button"
                    className="primary"
                    disabled={!m.active || busy}
                    onClick={() => onSend('yes')}
                  >
                    {m.confirmation.outcome === 'preview' ? 'Confirm order' : 'Approve amount'}
                  </button>
                  <button
                    type="button"
                    className="secondary"
                    disabled={!m.active || busy}
                    onClick={() => onSend('no')}
                  >
                    Not now
                  </button>
                </div>
              </div>
            )}
          </div>
        ))}
      </div>

      {showSuggestions && (
        <div id="suggestions" className="suggestions">
          {suggestions.map((s) => (
            <button
              key={s.label}
              type="button"
              className={s.hinglish ? 'hinglish' : ''}
              onClick={() => onSend(s.prompt)}
            >
              {s.label}
            </button>
          ))}
        </div>
      )}

      <form id="chatForm" className="composer" onSubmit={handleSubmit}>
        <button
          type="button"
          id="voice"
          className={`icon-btn ${listening ? 'listening' : ''}`}
          title={listening ? 'Stop listening' : 'Speak your request'}
          aria-label={listening ? 'Stop listening' : 'Speak your request'}
          onClick={handleVoice}
        >
          {listening ? '⏹' : '🎙'}
        </button>
        <select
          id="speech-language"
          name="speech-language"
          aria-label="Speech recognition language"
          className="speech-language"
          value={speechLang}
          onChange={(e) => setSpeechLang(e.target.value as 'en-IN' | 'hi-IN')}
        >
          <option value="en-IN">English</option>
          <option value="hi-IN">Hindi</option>
        </select>
        <input
          id="message"
          placeholder={listening ? 'Listening… speak now' : 'Ask Genie in English or Hinglish…'}
          maxLength={2000}
          required
          value={input}
          onChange={(e) => setInput(e.target.value)}
        />
        <button type="submit" className="primary" id="send" disabled={busy}>
          Send ↗
        </button>
      </form>

      <div className="composer-foot">
        <span>🔒 Every order requires your explicit confirmation.</span>
        <label className="toggle">
          <input
            type="checkbox"
            id="speak"
            checked={speakEnabled}
            onChange={(e) => onToggleSpeak(e.target.checked)}
          />{' '}
          Read aloud
        </label>
      </div>
    </section>
  );
}
