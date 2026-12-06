import { useEffect, useState, type FormEvent } from 'react';
import { CheckCircle2, Loader2 } from 'lucide-react';
import type { ExtractedSymptoms, FollowUpQuestion, NormalizedMapping } from '../types/triage';

interface FollowUpCardsProps {
  questions: FollowUpQuestion[];
  extracted: ExtractedSymptoms | null;
  normalizedMappings?: NormalizedMapping[];
  loading: boolean;
  error: string | null;
  onSubmitAnswers: (answers: Record<string, string>) => void;
}

export function FollowUpCards({
  questions,
  extracted,
  normalizedMappings = [],
  loading,
  error,
  onSubmitAnswers,
}: FollowUpCardsProps) {
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [otherMode, setOtherMode] = useState<Record<string, boolean>>({});
  const [otherText, setOtherText] = useState<Record<string, string>>({});

  useEffect(() => {
    setAnswers({});
    setOtherMode({});
    setOtherText({});
  }, [questions]);

  const selectOption = (questionId: string, option: string) => {
    setOtherMode((prev) => ({ ...prev, [questionId]: false }));
    setAnswers((prev) => ({ ...prev, [questionId]: option }));
  };

  const enableOther = (questionId: string) => {
    setOtherMode((prev) => ({ ...prev, [questionId]: true }));
    const existing = otherText[questionId]?.trim() ?? '';
    setAnswers((prev) => ({ ...prev, [questionId]: existing ? `Other: ${existing}` : '' }));
  };

  const updateOtherText = (questionId: string, value: string) => {
    setOtherText((prev) => ({ ...prev, [questionId]: value }));
    setAnswers((prev) => ({
      ...prev,
      [questionId]: value.trim() ? `Other: ${value.trim()}` : '',
    }));
  };

  const answeredCount = questions.filter((q) => Boolean(answers[q.id]?.trim())).length;
  const allAnswered = questions.length > 0 && answeredCount === questions.length;

  const handleSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!allAnswered || loading) return;
    onSubmitAnswers(answers);
  };

  return (
    <div className="mx-auto max-w-2xl space-y-5">
      {extracted && (
        <div className="rounded-2xl border border-slate-200 bg-white p-4 text-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
            Understood from your description
          </div>
          <div className="mt-2 flex flex-wrap gap-2">
            {extracted.symptoms.map((symptom) => (
              <span
                key={symptom}
                className="rounded-full bg-teal-50 px-3 py-1 text-xs font-medium text-teal-800 dark:bg-teal-950/60 dark:text-teal-200"
              >
                {symptom}
              </span>
            ))}
            {extracted.duration && (
              <span className="rounded-full bg-slate-100 px-3 py-1 text-xs text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                Duration: {extracted.duration}
              </span>
            )}
            {extracted.body_part && (
              <span className="rounded-full bg-indigo-50 px-3 py-1 text-xs text-indigo-700 dark:bg-indigo-950/60 dark:text-indigo-200">
                Region: {extracted.body_part}
              </span>
            )}
          </div>
          {normalizedMappings.length > 0 && (
            <div className="mt-2.5 text-xs text-slate-600 dark:text-slate-300">
              <span className="font-semibold">Hinglish/Hindi understood:</span>{' '}
              {normalizedMappings.map((m) => `${m.original} → ${m.standardized}`).join(' • ')}
            </div>
          )}
        </div>
      )}

      <form onSubmit={handleSubmit} className="space-y-4">
        <div className="flex items-center justify-between text-xs font-medium text-slate-500 dark:text-slate-400">
          <span>Quick follow-up questions</span>
          <span>
            {answeredCount} of {questions.length} answered
          </span>
        </div>

        {questions.map((q, idx) => (
          <fieldset
            key={q.id}
            className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
          >
            <legend className="text-sm font-semibold text-slate-900 dark:text-white">
              {idx + 1}. {q.question}
            </legend>
            <div className="mt-3 flex flex-wrap gap-2" role="radiogroup" aria-label={q.question}>
              {q.options.map((option) => {
                const selected = answers[q.id] === option;
                return (
                  <button
                    key={option}
                    type="button"
                    role="radio"
                    aria-checked={selected}
                    disabled={loading}
                    onClick={() => selectOption(q.id, option)}
                    className={`inline-flex items-center gap-1.5 rounded-xl border px-3.5 py-2 text-xs font-medium transition focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 ${
                      selected
                        ? 'border-teal-600 bg-teal-600 text-white shadow-sm'
                        : 'border-slate-200 bg-slate-50 text-slate-700 hover:border-teal-400 hover:bg-teal-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:border-teal-600'
                    }`}
                  >
                    {selected && <CheckCircle2 className="h-3.5 w-3.5" aria-hidden="true" />}
                    {option}
                  </button>
                );
              })}
              <button
                type="button"
                role="radio"
                aria-checked={Boolean(otherMode[q.id])}
                disabled={loading}
                onClick={() => enableOther(q.id)}
                className={`inline-flex items-center gap-1.5 rounded-xl border px-3.5 py-2 text-xs font-medium transition focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 ${
                  otherMode[q.id]
                    ? 'border-teal-600 bg-teal-600 text-white shadow-sm'
                    : 'border-dashed border-slate-300 bg-white text-slate-600 hover:border-teal-400 dark:border-slate-600 dark:bg-slate-800/70 dark:text-slate-300'
                }`}
              >
                Other (specify)
              </button>
            </div>
            {otherMode[q.id] && (
              <input
                type="text"
                aria-label={`Custom answer for ${q.question}`}
                placeholder="Type your specific detail here..."
                value={otherText[q.id] ?? ''}
                disabled={loading}
                onChange={(e) => updateOtherText(q.id, e.target.value)}
                className="mt-3 w-full rounded-xl border border-slate-300 bg-slate-50 px-3 py-2 text-xs text-slate-900 placeholder-slate-400 focus:border-teal-500 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-white"
              />
            )}
          </fieldset>
        ))}

        {error && (
          <div
            role="alert"
            className="rounded-xl border border-rose-300 bg-rose-50 px-4 py-3 text-sm text-rose-800 dark:border-rose-800 dark:bg-rose-950/50 dark:text-rose-200"
          >
            {error}
          </div>
        )}

        <div className="flex justify-end">
          <button
            type="submit"
            disabled={!allAnswered || loading}
            className="inline-flex items-center gap-2 rounded-xl bg-teal-600 px-5 py-2.5 text-sm font-semibold text-white shadow-sm hover:bg-teal-700 disabled:cursor-not-allowed disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500"
          >
            {loading ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" aria-hidden="true" />
                Evaluating guidance...
              </>
            ) : (
              'View Triage Guidance'
            )}
          </button>
        </div>
      </form>
    </div>
  );
}
