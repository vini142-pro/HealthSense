import { useEffect, useState, type FormEvent } from 'react';
import { Check, Loader2, Pencil, Send } from 'lucide-react';
import type { FamilyProfile, MedicalProfile } from '../types/triage';
import { BodyMapSVG } from './BodyMapSVG';
import { DisclaimerBanner } from './DisclaimerBanner';
import { VoiceInputButton } from './VoiceInputButton';

interface SymptomChatInputProps {
  emergencyNumber: string;
  selectedProfile: FamilyProfile | null;
  selectedMedicalProfile?: MedicalProfile | null;
  loading: boolean;
  error: string | null;
  onSubmit: (
    text: string,
    bodyPart: string | null,
    confirmedContext?: { age: number | null; conditions: string[] },
  ) => void;
}

const EXAMPLE_PROMPTS = [
  'Mild fever, sore throat, and cough for 2 days',
  'Kal se pet dard aur halka bukhaar hai',
  'मुझे कल से बुखार और खांसी है',
  'Headache and dizziness since morning, no chest pain',
];

export function SymptomChatInput({
  emergencyNumber,
  selectedProfile,
  selectedMedicalProfile,
  loading,
  error,
  onSubmit,
}: SymptomChatInputProps) {
  const [text, setText] = useState('');
  const [bodyPart, setBodyPart] = useState<string | null>(null);
  const [voiceError, setVoiceError] = useState<string | null>(null);

  const [editingProfileCtx, setEditingProfileCtx] = useState(false);
  const [confirmedAge, setConfirmedAge] = useState<string>(
    selectedProfile?.age !== null && selectedProfile?.age !== undefined
      ? String(selectedProfile.age)
      : '',
  );
  const [confirmedConditions, setConfirmedConditions] = useState<string>('');

  useEffect(() => {
    setConfirmedAge(
      selectedProfile?.age !== null && selectedProfile?.age !== undefined
        ? String(selectedProfile.age)
        : '',
    );
    const merged = Array.from(
      new Set([
        ...(selectedProfile?.existing_conditions ?? []),
        ...(selectedMedicalProfile?.chronic_conditions ?? []),
      ]),
    );
    setConfirmedConditions(merged.join(', '));
    setEditingProfileCtx(false);
  }, [selectedProfile, selectedMedicalProfile]);

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (text.trim().length < 3 || loading) return;
    if (selectedProfile) {
      const parsedAge = confirmedAge.trim() ? Number(confirmedAge) : null;
      const parsedConds = confirmedConditions
        .split(',')
        .map((c) => c.trim())
        .filter(Boolean);
      onSubmit(text.trim(), bodyPart, {
        age: Number.isNaN(parsedAge) ? null : parsedAge,
        conditions: parsedConds,
      });
    } else {
      onSubmit(text.trim(), bodyPart);
    }
  };

  return (
    <div className="mx-auto max-w-2xl space-y-5">
      <DisclaimerBanner emergencyNumber={emergencyNumber} compact />

      {selectedProfile && (
        <div className="rounded-xl border border-teal-200 bg-teal-50/70 px-4 py-2.5 text-xs text-teal-900 dark:border-teal-800 dark:bg-teal-950/40 dark:text-teal-200 space-y-2">
          <div className="flex items-center justify-between gap-2">
            <div>
              Checking symptoms for <strong>{selectedProfile.label}</strong>
              {confirmedAge ? ` (Age ${confirmedAge})` : ' (Age unspecified)'}
              {confirmedConditions
                ? ` • Conditions: ${confirmedConditions}`
                : ' • No chronic conditions listed'}
            </div>
            <button
              type="button"
              onClick={() => setEditingProfileCtx((prev) => !prev)}
              className="inline-flex items-center gap-1 rounded-lg border border-teal-300 bg-white px-2 py-1 text-[11px] font-medium text-teal-800 hover:bg-teal-100 dark:border-teal-700 dark:bg-slate-900 dark:text-teal-200"
            >
              {editingProfileCtx ? (
                <>
                  <Check className="h-3 w-3" aria-hidden="true" />
                  Confirm
                </>
              ) : (
                <>
                  <Pencil className="h-3 w-3" aria-hidden="true" />
                  Confirm / Edit
                </>
              )}
            </button>
          </div>
          {editingProfileCtx && (
            <div className="grid grid-cols-3 gap-2 pt-1">
              <input
                type="number"
                min="0"
                max="120"
                aria-label="Confirmed age"
                placeholder="Age"
                value={confirmedAge}
                onChange={(e) => setConfirmedAge(e.target.value)}
                className="rounded-lg border border-teal-300 bg-white px-2.5 py-1 text-slate-900 dark:border-teal-700 dark:bg-slate-900 dark:text-white"
              />
              <input
                type="text"
                aria-label="Confirmed existing conditions"
                placeholder="Conditions (comma-separated)"
                value={confirmedConditions}
                onChange={(e) => setConfirmedConditions(e.target.value)}
                className="col-span-2 rounded-lg border border-teal-300 bg-white px-2.5 py-1 text-slate-900 dark:border-teal-700 dark:bg-slate-900 dark:text-white"
              />
            </div>
          )}
        </div>
      )}

      <div className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="mb-4 flex items-start gap-3">
          <div className="rounded-2xl rounded-tl-sm bg-teal-50 px-4 py-3 text-sm text-slate-800 dark:bg-teal-950/60 dark:text-slate-100">
            Hi! Tell me what symptoms you are experiencing, how long they have lasted, and how severe
            they feel. You can write in <strong>English</strong> or <strong>Hinglish</strong>.
          </div>
        </div>

        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label
              htmlFor="symptom-input"
              className="block text-sm font-medium text-slate-700 dark:text-slate-200 mb-1.5"
            >
              Describe your symptoms
            </label>
            <textarea
              id="symptom-input"
              rows={4}
              value={text}
              onChange={(e) => setText(e.target.value)}
              placeholder="e.g., I have had a mild fever and sore throat for 2 days, or Mujhe kal se bukhaar aur khansi hai..."
              disabled={loading}
              aria-describedby="symptom-help"
              className="w-full rounded-xl border border-slate-300 bg-slate-50 p-3.5 text-sm text-slate-900 placeholder-slate-400 focus:border-teal-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-teal-500/30 dark:border-slate-700 dark:bg-slate-800 dark:text-white dark:placeholder-slate-500"
            />
            <p id="symptom-help" className="mt-1.5 text-xs text-slate-500 dark:text-slate-400">
              Never include personal names or IDs. For emergencies, call {emergencyNumber} immediately.
            </p>
          </div>

          <div>
            <span className="block text-xs font-medium text-slate-500 dark:text-slate-400 mb-2">
              Quick examples:
            </span>
            <div className="flex flex-wrap gap-2">
              {EXAMPLE_PROMPTS.map((sample) => (
                <button
                  key={sample}
                  type="button"
                  disabled={loading}
                  onClick={() => setText(sample)}
                  className="rounded-full border border-slate-200 bg-slate-50 px-3 py-1 text-xs text-slate-700 hover:border-teal-400 hover:bg-teal-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300 dark:hover:border-teal-600"
                >
                  {sample}
                </button>
              ))}
            </div>
          </div>

          <BodyMapSVG selectedRegion={bodyPart} onSelectRegion={setBodyPart} />

          {(error || voiceError) && (
            <div
              role="alert"
              className="rounded-xl border border-rose-300 bg-rose-50 px-4 py-3 text-sm text-rose-800 dark:border-rose-800 dark:bg-rose-950/50 dark:text-rose-200"
            >
              {error ?? voiceError}
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3">
            <VoiceInputButton
              disabled={loading}
              onTranscript={(transcript) => {
                setVoiceError(null);
                setText((prev) => (prev ? `${prev} ${transcript}` : transcript));
              }}
              onError={setVoiceError}
            />
            <button
              type="submit"
              disabled={loading || text.trim().length < 3}
              className="inline-flex items-center gap-2 rounded-xl bg-teal-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-teal-700 disabled:cursor-not-allowed disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500"
            >
              {loading ? (
                <>
                  <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                  Checking safety & symptoms...
                </>
              ) : (
                <>
                  Continue
                  <Send className="h-4 w-4" aria-hidden="true" />
                </>
              )}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
