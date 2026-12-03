import { BookOpen, ShieldCheck, Stethoscope } from 'lucide-react';
import type { EvidenceStrength, WhyThisResult } from '../types/triage';

interface WhyThisResultPanelProps {
  why: WhyThisResult;
}

const STRENGTH_BADGE: Record<EvidenceStrength, string> = {
  strong: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300',
  moderate: 'bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300',
  weak: 'bg-rose-100 text-rose-800 dark:bg-rose-950/60 dark:text-rose-300',
};

export function WhyThisResultPanel({ why }: WhyThisResultPanelProps) {
  return (
    <section
      aria-label="Why this result"
      className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="text-base font-bold text-slate-900 dark:text-white">Why this result?</h2>
        <div className="flex items-center gap-2">
          <span
            className={`rounded-full px-2.5 py-0.5 text-xs font-semibold capitalize ${
              STRENGTH_BADGE[why.evidence_strength]
            }`}
          >
            Evidence: {why.evidence_strength}
          </span>
          <span className="inline-flex items-center gap-1 rounded-full bg-teal-50 px-2.5 py-0.5 text-xs font-medium text-teal-800 dark:bg-teal-950/60 dark:text-teal-300">
            <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
            Safety Guard verified
          </span>
        </div>
      </div>

      <div className="mt-4 grid gap-4 md:grid-cols-3 text-xs">
        <div className="rounded-xl bg-slate-50 p-4 dark:bg-slate-800/60">
          <div className="flex items-center gap-1.5 font-semibold uppercase text-slate-600 dark:text-slate-300">
            <Stethoscope className="h-3.5 w-3.5 text-teal-600" aria-hidden="true" />
            Symptoms Influencing Urgency
          </div>
          <ul className="mt-2 space-y-1 text-slate-700 dark:text-slate-200">
            {why.symptom_factors.map((item) => (
              <li key={item}>• {item}</li>
            ))}
          </ul>
        </div>

        <div className="rounded-xl bg-slate-50 p-4 dark:bg-slate-800/60">
          <div className="font-semibold uppercase text-slate-600 dark:text-slate-300">
            Follow-up Context Used
          </div>
          {why.followup_factors.length > 0 ? (
            <ul className="mt-2 space-y-1 text-slate-700 dark:text-slate-200">
              {why.followup_factors.map((item) => (
                <li key={item}>• {item}</li>
              ))}
            </ul>
          ) : (
            <p className="mt-2 text-slate-500 dark:text-slate-400">No follow-up answers recorded.</p>
          )}
        </div>

        <div className="rounded-xl bg-slate-50 p-4 dark:bg-slate-800/60">
          <div className="flex items-center gap-1.5 font-semibold uppercase text-slate-600 dark:text-slate-300">
            <BookOpen className="h-3.5 w-3.5 text-indigo-500" aria-hidden="true" />
            Reference Sources Used
          </div>
          {why.sources_used.length > 0 ? (
            <ul className="mt-2 space-y-1 text-slate-700 dark:text-slate-200">
              {why.sources_used.map((src) => (
                <li key={src}>• {src}</li>
              ))}
            </ul>
          ) : (
            <p className="mt-2 text-slate-500 dark:text-slate-400">
              Weak retrieval match — conservative guidance applied.
            </p>
          )}
        </div>
      </div>
    </section>
  );
}
