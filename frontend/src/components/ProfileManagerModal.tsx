import { useState, type FormEvent } from 'react';
import { Trash2, UserPlus, Users, X } from 'lucide-react';
import type { FamilyProfile } from '../types/triage';

interface ProfileManagerModalProps {
  profiles: FamilyProfile[];
  selectedProfileId: string | null;
  privacyMode: boolean;
  onSelectProfile: (profile: FamilyProfile | null) => void;
  onCreateProfile: (payload: {
    label: string;
    relationship_type: FamilyProfile['relationship_type'];
    age: number | null;
    existing_conditions: string[];
    allergies: string[];
  }) => Promise<void>;
  onDeleteProfile: (profileId: string) => Promise<void>;
  onClose: () => void;
}

export function ProfileManagerModal({
  profiles,
  selectedProfileId,
  privacyMode,
  onSelectProfile,
  onCreateProfile,
  onDeleteProfile,
  onClose,
}: ProfileManagerModalProps) {
  const [label, setLabel] = useState('');
  const [relationship, setRelationship] = useState<FamilyProfile['relationship_type']>('self');
  const [age, setAge] = useState('');
  const [conditions, setConditions] = useState('');
  const [saving, setSaving] = useState(false);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    if (!label.trim()) return;
    setSaving(true);
    try {
      await onCreateProfile({
        label: label.trim(),
        relationship_type: relationship,
        age: age ? Number(age) : null,
        existing_conditions: conditions
          .split(',')
          .map((c) => c.trim())
          .filter(Boolean),
        allergies: [],
      });
      setLabel('');
      setAge('');
      setConditions('');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Family profiles"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4"
    >
      <div className="w-full max-w-lg rounded-2xl border border-slate-200 bg-white p-6 shadow-xl dark:border-slate-800 dark:bg-slate-900 space-y-5">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 font-bold text-slate-900 dark:text-white">
            <Users className="h-5 w-5 text-teal-600" aria-hidden="true" />
            <span>Family Profiles</span>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close family profiles"
            className="rounded-lg p-1 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {privacyMode && (
          <div className="rounded-xl bg-amber-50 px-3 py-2 text-xs text-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
            Privacy Mode is active — profiles created now stay only in browser memory and are not
            persisted to the database.
          </div>
        )}

        <div className="space-y-2 max-h-48 overflow-y-auto">
          <button
            type="button"
            onClick={() => onSelectProfile(null)}
            className={`w-full rounded-xl border px-3.5 py-2.5 text-left text-xs transition ${
              selectedProfileId === null
                ? 'border-teal-600 bg-teal-50 dark:bg-teal-950/40'
                : 'border-slate-200 dark:border-slate-700'
            }`}
          >
            <div className="font-semibold">Guest / No Profile Selected</div>
            <div className="text-slate-500 dark:text-slate-400">Ask age and conditions each time</div>
          </button>

          {profiles.map((profile) => (
            <div
              key={profile.id}
              className={`flex items-center justify-between rounded-xl border px-3.5 py-2.5 text-xs ${
                selectedProfileId === profile.id
                  ? 'border-teal-600 bg-teal-50 dark:bg-teal-950/40'
                  : 'border-slate-200 dark:border-slate-700'
              }`}
            >
              <button
                type="button"
                onClick={() => onSelectProfile(profile)}
                className="flex-1 text-left"
              >
                <div className="font-semibold text-slate-900 dark:text-white">
                  {profile.label} ({profile.relationship_type})
                </div>
                <div className="text-slate-500 dark:text-slate-400">
                  {profile.age !== null ? `Age ${profile.age}` : 'Age unspecified'} •{' '}
                  {profile.existing_conditions.length > 0
                    ? profile.existing_conditions.join(', ')
                    : 'No chronic conditions'}
                </div>
              </button>
              <button
                type="button"
                aria-label={`Delete ${profile.label}`}
                onClick={() => onDeleteProfile(profile.id)}
                className="ml-2 rounded-lg p-1.5 text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/40"
              >
                <Trash2 className="h-3.5 w-3.5" />
              </button>
            </div>
          ))}
        </div>

        <form onSubmit={handleCreate} className="border-t border-slate-200 pt-4 dark:border-slate-800 space-y-3 text-xs">
          <div className="font-semibold text-slate-800 dark:text-slate-200">Add Family Profile</div>
          <div className="grid grid-cols-3 gap-2">
            <input
              type="text"
              placeholder="Name / Label"
              value={label}
              onChange={(e) => setLabel(e.target.value)}
              className="rounded-lg border border-slate-300 bg-slate-50 px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
            />
            <select
              value={relationship}
              onChange={(e) => setRelationship(e.target.value as FamilyProfile['relationship_type'])}
              className="rounded-lg border border-slate-300 bg-slate-50 px-2 py-1.5 dark:border-slate-700 dark:bg-slate-800"
            >
              <option value="self">Self</option>
              <option value="child">Child</option>
              <option value="parent">Parent</option>
              <option value="partner">Partner</option>
              <option value="other">Other</option>
            </select>
            <input
              type="number"
              min="0"
              max="120"
              placeholder="Age"
              value={age}
              onChange={(e) => setAge(e.target.value)}
              className="rounded-lg border border-slate-300 bg-slate-50 px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
            />
          </div>
          <div className="flex gap-2">
            <input
              type="text"
              placeholder="Existing conditions (comma-separated, e.g. asthma, diabetes)"
              value={conditions}
              onChange={(e) => setConditions(e.target.value)}
              className="flex-1 rounded-lg border border-slate-300 bg-slate-50 px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
            />
            <button
              type="submit"
              disabled={saving || !label.trim()}
              className="inline-flex items-center gap-1 rounded-lg bg-teal-600 px-3 py-1.5 font-semibold text-white hover:bg-teal-700 disabled:opacity-50"
            >
              <UserPlus className="h-3.5 w-3.5" />
              Add
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
