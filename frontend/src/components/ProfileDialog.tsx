import { FormEvent, useEffect, useRef, useState } from 'react';
import { apiFetch } from '../api';
import { CITIES, Diet, Profile } from '../types';

interface ProfileDialogProps {
  open: boolean;
  profile: Profile;
  token: string;
  onClose: () => void;
  onSaved: (profile: Profile) => void;
}

export function ProfileDialog({ open, profile, token, onClose, onSaved }: ProfileDialogProps) {
  const dialogRef = useRef<HTMLDialogElement>(null);
  const [city, setCity] = useState(profile.city);
  const [diet, setDiet] = useState<Diet>(profile.diet);
  const [allergens, setAllergens] = useState(profile.allergens.join(', '));
  const [budget, setBudget] = useState(String(profile.budget));
  const [address, setAddress] = useState(profile.address);
  const [lat, setLat] = useState(profile.lat != null ? String(profile.lat) : '');
  const [lng, setLng] = useState(profile.lng != null ? String(profile.lng) : '');
  const [error, setError] = useState('');

  useEffect(() => {
    const dlg = dialogRef.current;
    if (!dlg) return;
    if (open) {
      setCity(profile.city);
      setDiet(profile.diet);
      setAllergens(profile.allergens.join(', '));
      setBudget(String(profile.budget));
      setAddress(profile.address);
      setLat(profile.lat != null ? String(profile.lat) : '');
      setLng(profile.lng != null ? String(profile.lng) : '');
      setError('');
      if (!dlg.open) dlg.showModal();
    } else if (dlg.open) {
      dlg.close();
    }
  }, [open, profile]);

  const handleSubmit = async (e: FormEvent) => {
    e.preventDefault();
    setError('');
    if ((lat.trim() === '') !== (lng.trim() === '')) {
      setError('Enter both latitude and longitude, or leave both blank.');
      return;
    }
    try {
      const updated = await apiFetch<Profile>('/api/profile', token, {
        method: 'PUT',
        body: JSON.stringify({
          city,
          diet,
          allergens: allergens
            .split(',')
            .map((x) => x.trim())
            .filter(Boolean),
          budget: Number(budget),
          address,
          lat: lat === '' ? null : Number(lat),
          lng: lng === '' ? null : Number(lng),
        }),
      });
      onSaved(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to save profile');
    }
  };

  return (
    <dialog id="profileDialog" ref={dialogRef} onCancel={onClose}>
      <form id="profileForm" onSubmit={handleSubmit}>
        <h2>Your profile</h2>
        <label>
          City
          <select id="pCity" value={city} onChange={(e) => setCity(e.target.value)}>
            {CITIES.map((c) => (
              <option key={c} value={c}>
                {c}
              </option>
            ))}
          </select>
        </label>
        <label>
          Diet
          <select id="pDiet" value={diet} onChange={(e) => setDiet(e.target.value as Diet)}>
            <option value="veg">Vegetarian</option>
            <option value="jain">Jain</option>
            <option value="eggetarian">Eggetarian</option>
            <option value="nonveg">Non-vegetarian</option>
          </select>
        </label>
        <label>
          Allergens
          <input id="pAllergens" value={allergens} onChange={(e) => setAllergens(e.target.value)} />
        </label>
        <label>
          Budget (₹)
          <input
            id="pBudget"
            type="number"
            min={1}
            required
            value={budget}
            onChange={(e) => setBudget(e.target.value)}
          />
        </label>
        <label>
          Address
          <input id="pAddress" value={address} onChange={(e) => setAddress(e.target.value)} />
        </label>
        <div className="split">
          <label>
            Latitude (optional)
            <input
              id="pLat"
              type="number"
              step="any"
              min={-90}
              max={90}
              value={lat}
              onChange={(e) => setLat(e.target.value)}
            />
          </label>
          <label>
            Longitude (optional)
            <input
              id="pLng"
              type="number"
              step="any"
              min={-180}
              max={180}
              value={lng}
              onChange={(e) => setLng(e.target.value)}
            />
          </label>
        </div>
        <p className="muted">Changing your profile resets the cart and pending order confirmation.</p>
        <p id="profileError" className="error">
          {error}
        </p>
        <div className="split">
          <button id="closeProfile" type="button" className="secondary" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="primary">
            Save profile
          </button>
        </div>
      </form>
    </dialog>
  );
}
