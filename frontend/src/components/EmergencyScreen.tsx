import { AlertOctagon, PhoneCall, RotateCcw } from 'lucide-react';
import type { RedFlagResult, TriageResult } from '../types/triage';

interface EmergencyScreenProps {
  redFlag: RedFlagResult;
  result: TriageResult | null;
  emergencyNumber: string;
  onStartOver: () => void;
}

export function EmergencyScreen({
  redFlag,
  result,
  emergencyNumber,
  onStartOver,
}: EmergencyScreenProps) {
  return (
    <section
      role="alert"
      aria-live="assertive"
      aria-label="Emergency medical alert"
      className="rounded-3xl border-2 border-rose-500 bg-rose-600 p-6 sm:p-10 text-white shadow-xl"
    >
      <div className="flex flex-col gap-6">
        <div className="flex items-start gap-4">
          <div className="flex h-14 w-14 shrink-0 items-center justify-center rounded-2xl bg-white/20">
            <AlertOctagon className="h-8 w-8 text-white" aria-hidden="true" />
          </div>
          <div>
            <span className="inline-block rounded-full bg-white/20 px-3 py-1 text-xs font-bold uppercase tracking-wider">
              Urgent Care Now — Red Flag Detected
            </span>
            <h1 className="mt-2 text-2xl sm:text-3xl font-extrabold tracking-tight">
              Seek Immediate Emergency Medical Care
            </h1>
            <p className="mt-2 text-base text-rose-50 leading-relaxed">{redFlag.message}</p>
          </div>
        </div>

        <div className="rounded-2xl bg-rose-950/40 p-5 border border-white/20">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <PhoneCall className="h-6 w-6 text-white" aria-hidden="true" />
              <div>
                <div className="text-xs uppercase tracking-wider text-rose-200">
                  Emergency Services
                </div>
                <div className="text-2xl font-extrabold">{emergencyNumber}</div>
              </div>
            </div>
            <span className="rounded-xl bg-white px-4 py-2 text-sm font-bold text-rose-700">
              Call now or go to nearest ER
            </span>
          </div>
        </div>

        {redFlag.matched_rules.length > 0 && (
          <div className="rounded-2xl bg-white/10 p-5 space-y-2.5">
            <h2 className="text-sm font-bold uppercase tracking-wide text-rose-100">
              Warning signs detected
            </h2>
            <ul className="space-y-2 text-sm">
              {redFlag.matched_rules.map((rule) => (
                <li key={rule.rule_id} className="rounded-xl bg-white/10 p-3">
                  <div className="font-semibold">{rule.description}</div>
                  <div className="text-rose-100 text-xs mt-1">{rule.action}</div>
                </li>
              ))}
            </ul>
          </div>
        )}

        {result && result.what_to_do_next.length > 0 && (
          <div className="rounded-2xl bg-white/10 p-5">
            <h2 className="text-sm font-bold uppercase tracking-wide text-rose-100 mb-2">
              Immediate Safety Steps
            </h2>
            <ul className="list-disc pl-5 space-y-1 text-sm text-rose-50">
              {result.what_to_do_next.map((step) => (
                <li key={step}>{step}</li>
              ))}
            </ul>
          </div>
        )}

        <div className="flex flex-wrap items-center justify-between gap-4 border-t border-white/20 pt-4 text-xs text-rose-100">
          <p>This is not a medical diagnosis. Rule-based emergency screening ran before AI reasoning.</p>
          <button
            type="button"
            onClick={onStartOver}
            className="inline-flex items-center gap-1.5 rounded-xl bg-white/20 px-4 py-2 text-xs font-semibold text-white hover:bg-white/30 focus:outline-none focus-visible:ring-2 focus-visible:ring-white"
          >
            <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
            Start new check
          </button>
        </div>
      </div>
    </section>
  );
}
