import { FormEvent, useEffect, useRef, useState } from 'react';
import { apiFetch } from '../api';
import { CITIES, Diet, Profile } from '../types';

interface AuthViewProps {
  open: boolean;
  initialMode: 'signin' | 'signup';
  onCancel: () => void;
  onAuthenticated: (token: string) => Promise<void>;
}

export function AuthView({ open, initialMode, onCancel, onAuthenticated }: AuthViewProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [signingUp, setSigningUp] = useState(initialMode === 'signup');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [city, setCity] = useState<string>('Bengaluru');
  const [diet, setDiet] = useState<Diet>('veg');
  const [allergens, setAllergens] = useState('');
  const [budget, setBudget] = useState('500');
  const [address, setAddress] = useState('');
  const [error, setError] = useState('');
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    setSigningUp(initialMode === 'signup');
    setError('');
  }, [initialMode, open]);

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (open && !dlg.open) dlg.showModal();
    else if (!open && dlg.open) dlg.close();
  }, [open]);

  const buildProfile = (): Profile => ({
    city,
    diet,
    allergens: allergens
      .split(',')
      .map((x) => x.trim())
      .filter(Boolean),
    budget: Number(budget) || 500,
    address,
  });

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    setSubmitting(true);
    try {
      const body = signingUp
        ? { email, password, profile: buildProfile() }
        : { email, password };
      const data = await apiFetch<{ token: string }>(
        signingUp ? '/api/signup' : '/api/login',
        null,
        { method: 'POST', body: JSON.stringify(body) },
      );
      setPassword('');
      await onAuthenticated(data.token);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Authentication failed');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <dialog id="authDialog" className="auth-dialog" ref={dialogRef} onCancel={onCancel}>
      <div className="dialog-head">
        <div className="brand-inline">
          <span className="logo small">T</span>
          <b>
            Twiggy<span> Genie</span>
          </b>
        </div>
        <button type="button" className="icon-close" aria-label="Close" onClick={onCancel}>
          ×
        </button>
      </div>

      <div className="auth-tabs" role="tablist">
        <button
          type="button"
          role="tab"
          aria-selected={signingUp}
          className={signingUp ? 'active' : ''}
          onClick={() => {
            setSigningUp(true);
            setError('');
          }}
        >
          Create account
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={!signingUp}
          className={!signingUp ? 'active' : ''}
          onClick={() => {
            setSigningUp(false);
            setError('');
          }}
        >
          Sign in
        </button>
      </div>

      <h2 id="authTitle">{signingUp ? 'Personalize your Genie' : 'Welcome back'}</h2>
      <p className="subtitle">
        {signingUp
          ? 'Set your diet, allergies, and default budget once.'
          : 'Sign in to continue your cart and live orders.'}
      </p>

      <form id="authForm" onSubmit={handleSubmit}>
        <label>
          Email
          <input
            id="email"
            name="email"
            type="email"
            required
            autoComplete="email"
            placeholder="you@example.com"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
          />
        </label>
        <label>
          Password
          <input
            id="password"
            name="password"
            type="password"
            required
            minLength={signingUp ? 8 : 1}
            autoComplete={signingUp ? 'new-password' : 'current-password'}
            placeholder={signingUp ? 'At least 8 characters' : 'Enter your password'}
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </label>
        {signingUp && (
          <div id="signupFields">
            <div className="split">
              <label>
                City
                <select id="city" name="city" value={city} onChange={(e) => setCity(e.target.value)}>
                  {CITIES.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
              </label>
              <label>
                Diet
                <select
                  id="diet"
                  name="diet"
                  value={diet}
                  onChange={(e) => setDiet(e.target.value as Diet)}
                >
                  <option value="veg">Vegetarian</option>
                  <option value="jain">Jain</option>
                  <option value="eggetarian">Eggetarian</option>
                  <option value="nonveg">Non-veg</option>
                </select>
              </label>
            </div>
            <label>
              Allergens (comma separated)
              <input
                id="allergens"
                name="allergens"
                placeholder="peanut, dairy"
                value={allergens}
                onChange={(e) => setAllergens(e.target.value)}
              />
            </label>
            <div className="split">
              <label>
                Budget (₹)
                <input
                  id="budget"
                  name="budget"
                  type="number"
                  min={1}
                  required
                  value={budget}
                  onChange={(e) => setBudget(e.target.value)}
                />
              </label>
              <label>
                Address
                <input
                  id="address"
                  name="address"
                  placeholder="Indiranagar, BLR"
                  value={address}
                  onChange={(e) => setAddress(e.target.value)}
                />
              </label>
            </div>
          </div>
        )}
        <button type="submit" className="primary wide" id="submitAuth" disabled={submitting}>
          {submitting ? 'Please wait…' : signingUp ? 'Create account & start' : 'Sign in'}
        </button>
      </form>

      <p id="authError" className="error" aria-live="polite">
        {error}
      </p>
    </dialog>
  );
}
