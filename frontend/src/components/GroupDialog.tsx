import { FormEvent, useCallback, useEffect, useRef, useState } from 'react';
import { apiFetch } from '../api';
import { GroupView } from '../types';

interface GroupDialogProps {
  open: boolean;
  invite: string | null;
  token: string;
  onClose: () => void;
  onChanged: () => void;
}

export function GroupDialog({ open, invite, token, onClose, onChanged }: GroupDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [query, setQuery] = useState('');
  const [view, setView] = useState<GroupView | null>(null);
  const [error, setError] = useState('');
  const [copied, setCopied] = useState(false);

  const shareUrl = invite ? `${window.location.origin}/?group=${encodeURIComponent(invite)}` : '';

  const load = useCallback(
    async (q = '') => {
      if (!invite) return;
      try {
        const data = await apiFetch<GroupView>(
          `/api/groups/${encodeURIComponent(invite)}?query=${encodeURIComponent(q)}`,
          token,
        );
        setError('');
        setView(data);
      } catch (err) {
        setView(null);
        setError(err instanceof Error ? err.message : 'Unable to load group order');
      }
    },
    [invite, token],
  );

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (open && !dlg.open) {
      dlg.showModal();
      void load(query);
    } else if (!open && dlg.open) {
      dlg.close();
    }
  }, [open, load]);

  const handleSearch = (e: FormEvent) => {
    e.preventDefault();
    void load(query);
  };

  const handleAdd = async (dishId: string) => {
    if (!invite) return;
    try {
      const updated = await apiFetch<GroupView>(
        `/api/groups/${encodeURIComponent(invite)}/items`,
        token,
        { method: 'POST', body: JSON.stringify({ dish_id: dishId, quantity: 1 }) },
      );
      setView(updated);
      setError('');
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Could not add dish');
    }
  };

  const handleCopy = async () => {
    try {
      await navigator.clipboard.writeText(shareUrl);
      setCopied(true);
      setTimeout(() => setCopied(false), 1800);
    } catch {
      // clipboard blocked
    }
  };

  return (
    <dialog id="groupDialog" ref={dialogRef} onCancel={onClose}>
      <h2>Group order</h2>
      <p className="muted">
        Friends in the same city can add compatible dishes to the host&apos;s cart. Only the host
        can place the order.
      </p>
      <label className="muted">
        Invitation link
        <input id="groupLink" readOnly value={shareUrl} />
      </label>
      <button id="copyGroup" type="button" className="secondary wide" onClick={handleCopy}>
        {copied ? 'Copied' : 'Copy invitation'}
      </button>
      <form id="groupSearch" onSubmit={handleSearch}>
        <input
          id="groupQuery"
          placeholder="Search dishes"
          value={query}
          onChange={(e) => setQuery(e.target.value)}
        />
        <button type="submit" className="primary wide">
          Find food
        </button>
      </form>
      <p id="groupTotal" className="muted">
        {view
          ? `Shared cart: ₹${view.total} of ₹${view.budget} · ${
              view.items.map((i) => `${i.quantity} × ${i.name}`).join(', ') || 'empty'
            }`
          : ''}
      </p>
      <div id="groupItems" className="cart-items group-list">
        {view?.dishes.map((d) => (
          <div key={d.id} className="cart-item">
            <strong>{d.name}</strong>
            <small>
              {d.restaurant_name} · ₹{d.price}
            </small>
            <button type="button" className="secondary" onClick={() => handleAdd(d.id)}>
              Add to group
            </button>
          </div>
        ))}
        {view && view.dishes.length === 0 && (
          <p className="muted">No compatible dishes within the remaining budget.</p>
        )}
      </div>
      <p id="groupError" className="error">
        {error}
      </p>
      <button id="closeGroup" type="button" className="secondary wide" onClick={onClose}>
        Close
      </button>
    </dialog>
  );
}
