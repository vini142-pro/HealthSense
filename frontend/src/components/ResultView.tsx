import { useState } from 'react';
import {
  AlertCircle,
  CheckCircle,
  Clock,
  ExternalLink,
  HelpCircle,
  Info,
  RotateCcw,
  ShieldCheck,
  ThumbsDown,
  ThumbsUp,
} from 'lucide-react';
import { submitFeedback } from '../api/client';
import type { LikelihoodLevel, TriageResult } from '../types/triage';
import { DisclaimerBanner } from './DisclaimerBanner';
import { DoctorSummaryCard } from './DoctorSummaryCard';
import { NearbyCareFinder } from './NearbyCareFinder';
import { TimelineTracker } from './TimelineTracker';
import { UrgencyMeter } from './UrgencyMeter';
import { WhyThisResultPanel } from './WhyThisResultPanel';

interface ResultViewProps {
  result: TriageResult;
  privacyMode?: boolean;
  onOpenDoctors?: () => void;
  onStartOver: () => void;
}

const LIKELIHOOD_BADGE: Record<LikelihoodLevel, string> = {
  likely: 'bg-teal-100 text-teal-800 dark:bg-teal-950/60 dark:text-teal-300',
  possible: 'bg-sky-100 text-sky-800 dark:bg-sky-950/60 dark:text-sky-300',
  'less likely': 'bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300',
};

export function ResultView({
  result,
  privacyMode = false,
  onOpenDoctors,
  onStartOver,
}: ResultViewProps) {
  const [feedbackSent, setFeedbackSent] = useState(false);

  const handleFeedback = async (helpful: boolean) => {
    try {
      await submitFeedback({
        session_id: result.session_id,
        rating: helpful ? 5 : 2,
        helpful,
      });
      setFeedbackSent(true);
    } catch {
      // non-blocking feedback UI
    }
  };

  const citations = result.citations ?? [];

  return (
    <div className="space-y-6">
      <DisclaimerBanner emergencyNumber={result.emergency_number} />

      <UrgencyMeter urgency={result.urgency} label={result.urgency_label} />

      {result.uncertain_context_note && (
        <div
          role="status"
          className="flex items-start gap-3 rounded-2xl border border-amber-300 bg-amber-50 p-4 text-sm text-amber-950 dark:border-amber-700 dark:bg-amber-950/40 dark:text-amber-100"
        >
          <Info className="mt-0.5 h-5 w-5 shrink-0 text-amber-600" aria-hidden="true" />
          <div>
            <div className="font-semibold">Limited Evidence Notice</div>
            <p className="mt-0.5 text-xs leading-relaxed">{result.uncertain_context_note}</p>
          </div>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-3">
        <section className="lg:col-span-2 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h2 className="text-base font-bold text-slate-900 dark:text-white">
            Possible Explanations (Not a Diagnosis)
          </h2>
          <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            These general possibilities are meant to help you prepare for a clinical conversation.
          </p>

          <div className="mt-4 space-y-3">
            {result.possible_explanations.map((item) => (
              <div
                key={item.name}
                className="rounded-xl border border-slate-100 bg-slate-50 p-4 dark:border-slate-800 dark:bg-slate-800/60"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="text-sm font-semibold text-slate-900 dark:text-white">
                    {item.name}
                  </h3>
                  <span
                    className={`rounded-full px-2.5 py-0.5 text-xs font-semibold capitalize ${
                      LIKELIHOOD_BADGE[item.likelihood]
                    }`}
                  >
                    {item.likelihood}
                  </span>
                </div>
                <p className="mt-1.5 text-xs text-slate-600 dark:text-slate-300 leading-relaxed">
                  {item.rationale}
                </p>
                {(item.influencing_answers?.length ?? 0) > 0 && (
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {item.influencing_answers!.map((inf) => (
                      <span
                        key={inf}
                        className="rounded-md bg-white/80 px-2 py-0.5 text-[11px] text-slate-700 border border-slate-200 dark:bg-slate-900 dark:text-slate-300 dark:border-slate-700"
                      >
                        {inf}
                      </span>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        </section>

        <aside className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900 space-y-4">
          <div>
            <div className="flex items-center justify-between text-xs font-semibold uppercase text-slate-500 dark:text-slate-400">
              <span>Assessment Confidence</span>
              <span>{Math.round(result.confidence * 100)}%</span>
            </div>
            <div className="mt-2 h-2 w-full rounded-full bg-slate-100 dark:bg-slate-800">
              <div
                className="h-full rounded-full bg-teal-600"
                style={{ width: `${Math.round(result.confidence * 100)}%` }}
              />
            </div>
            <p className="mt-1.5 text-[11px] text-slate-500 dark:text-slate-400">
              {result.confidence >= 0.75
                ? 'High clarity based on symptom & follow-up context.'
                : result.confidence >= 0.55
                  ? 'Moderate certainty — answering missing details or seeing a clinician helps.'
                  : 'Low certainty — limited match or missing clinical details.'}
            </p>
          </div>

          <div>
            <h3 className="text-xs font-semibold uppercase text-slate-500 dark:text-slate-400 mb-2">
              Key Factors Considered
            </h3>
            <ul className="space-y-1.5 text-xs text-slate-700 dark:text-slate-300">
              {result.key_factors.map((factor) => (
                <li key={factor} className="flex items-start gap-1.5">
                  <CheckCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-teal-600" aria-hidden="true" />
                  <span>{factor}</span>
                </li>
              ))}
            </ul>
          </div>

          {(result.what_i_still_dont_know?.length ?? 0) > 0 && (
            <div>
              <h3 className="text-xs font-semibold uppercase text-slate-500 dark:text-slate-400 mb-2">
                What I Still Don&apos;t Know
              </h3>
              <ul className="space-y-1 text-xs text-slate-600 dark:text-slate-400">
                {result.what_i_still_dont_know!.map((item) => (
                  <li key={item} className="flex items-start gap-1.5">
                    <HelpCircle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-amber-500" aria-hidden="true" />
                    <span>{item}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}

          {result.missing_info.length > 0 && (
            <div>
              <h3 className="text-xs font-semibold uppercase text-slate-500 dark:text-slate-400 mb-2">
                Missing Info That Could Help
              </h3>
              <ul className="space-y-1 text-xs text-slate-600 dark:text-slate-400">
                {result.missing_info.map((info) => (
                  <li key={info} className="flex items-center gap-1.5">
                    <HelpCircle className="h-3.5 w-3.5 shrink-0 text-amber-500" aria-hidden="true" />
                    <span>{info}</span>
                  </li>
                ))}
              </ul>
            </div>
          )}
        </aside>
      </div>

      {result.why_this_result && <WhyThisResultPanel why={result.why_this_result} />}

      <div className="grid gap-6 md:grid-cols-2">
        <section className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <h2 className="text-base font-bold text-slate-900 dark:text-white">What to do next</h2>
          <ul className="mt-3 space-y-2 text-sm text-slate-700 dark:text-slate-300">
            {result.what_to_do_next.map((step) => (
              <li key={step} className="flex items-start gap-2">
                <CheckCircle className="mt-0.5 h-4 w-4 shrink-0 text-teal-600" aria-hidden="true" />
                <span>{step}</span>
              </li>
            ))}
          </ul>
        </section>

        <section className="rounded-2xl border border-rose-200 bg-rose-50/70 p-6 dark:border-rose-900/60 dark:bg-rose-950/30">
          <h2 className="text-base font-bold text-rose-900 dark:text-rose-200">
            Seek urgent care if
          </h2>
          <ul className="mt-3 space-y-2 text-sm text-rose-900 dark:text-rose-100">
            {result.seek_urgent_care_if.map((warning) => (
              <li key={warning} className="flex items-start gap-2">
                <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600 dark:text-rose-400" aria-hidden="true" />
                <span>{warning}</span>
              </li>
            ))}
          </ul>
        </section>
      </div>

      {citations.length > 0 && (
        <section
          aria-label="Trusted health citations"
          className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900"
        >
          <h2 className="text-base font-bold text-slate-900 dark:text-white">
            Trusted Health References
          </h2>
          <div className="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {citations.map((cite) => (
              <a
                key={`${cite.source_org}-${cite.title}`}
                href={cite.url}
                target="_blank"
                rel="noreferrer"
                className="group rounded-xl border border-slate-200 bg-slate-50 p-4 hover:border-teal-500 dark:border-slate-800 dark:bg-slate-800/60 transition"
              >
                <div className="flex items-center justify-between text-xs font-semibold text-teal-700 dark:text-teal-300">
                  <span>{cite.source_org}</span>
                  <ExternalLink className="h-3.5 w-3.5 opacity-70 group-hover:opacity-100" aria-hidden="true" />
                </div>
                <div className="mt-1 text-sm font-semibold text-slate-900 dark:text-white">
                  {cite.title}
                </div>
                <p className="mt-1.5 line-clamp-3 text-xs text-slate-600 dark:text-slate-300">
                  {cite.snippet}
                </p>
              </a>
            ))}
          </div>
        </section>
      )}

      {(result.while_waiting_guidance?.length ?? 0) > 0 && (
        <section
          aria-label="While waiting for your doctor consultation"
          className="rounded-2xl border border-teal-200 bg-teal-50/70 p-6 dark:border-teal-900/60 dark:bg-teal-950/30"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-2">
              <Clock className="h-5 w-5 text-teal-700 dark:text-teal-300" aria-hidden="true" />
              <h2 className="text-base font-bold text-slate-900 dark:text-white">
                While Waiting for Your Consultation (Safe Comfort &amp; Intake)
              </h2>
            </div>
            <span className="inline-flex items-center gap-1 rounded-full bg-white px-2.5 py-0.5 text-[11px] font-semibold text-teal-800 dark:bg-slate-900 dark:text-teal-200">
              <ShieldCheck className="h-3.5 w-3.5" aria-hidden="true" />
              Drug-free comfort tips
            </span>
          </div>
          <p className="mt-1 text-xs text-slate-600 dark:text-slate-300">
            If your doctor consultation is delayed, these symptom-specific comfort and hydration
            steps are safe in the meantime (we never recommend medicines or dosages).
          </p>
          <ul className="mt-3 space-y-2 text-sm text-slate-800 dark:text-slate-200">
            {result.while_waiting_guidance!.map((tip) => (
              <li key={tip} className="flex items-start gap-2">
                <CheckCircle className="mt-0.5 h-4 w-4 shrink-0 text-teal-600" aria-hidden="true" />
                <span>{tip}</span>
              </li>
            ))}
          </ul>
        </section>
      )}

      <NearbyCareFinder urgency={result.urgency} />

      {onOpenDoctors && (
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-teal-200 bg-teal-50/70 px-5 py-4 dark:border-teal-900/60 dark:bg-teal-950/30">
          <div className="text-xs text-slate-700 dark:text-slate-200">
            <div className="font-bold text-sm text-slate-900 dark:text-white">
              Need to book an in-person visit?
            </div>
            <div>
              Browse specialty-matched demo doctors by distance and fee, with an automatic
              what-to-carry checklist.
            </div>
          </div>
          <button
            type="button"
            onClick={onOpenDoctors}
            className="rounded-xl bg-teal-600 px-4 py-2 text-xs font-semibold text-white hover:bg-teal-700"
          >
            Find Doctors &amp; Book
          </button>
        </div>
      )}

      <DoctorSummaryCard
        summary={result.doctor_summary}
        fullResult={result}
        privacyMode={privacyMode}
      />

      {privacyMode ? (
        <div className="rounded-2xl border border-indigo-200 bg-indigo-50/70 p-4 text-xs text-indigo-900 dark:border-indigo-800 dark:bg-indigo-950/40 dark:text-indigo-200">
          Privacy Mode is active — daily check-in history and feedback are disabled so nothing is
          saved on the server.
        </div>
      ) : (
        <TimelineTracker sessionId={result.session_id} />
      )}

      <div className="flex flex-wrap items-center justify-between gap-4 rounded-2xl border border-slate-200 bg-white px-5 py-4 dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center gap-3 text-sm">
          {feedbackSent ? (
            <span className="text-teal-700 dark:text-teal-300 font-medium">
              Thank you for your feedback!
            </span>
          ) : (
            <>
              <span className="text-slate-600 dark:text-slate-300">Was this guidance clear?</span>
              <button
                type="button"
                onClick={() => handleFeedback(true)}
                aria-label="Yes, helpful"
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
              >
                <ThumbsUp className="h-3.5 w-3.5" /> Yes
              </button>
              <button
                type="button"
                onClick={() => handleFeedback(false)}
                aria-label="No, needs improvement"
                className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-medium hover:bg-slate-100 dark:border-slate-700 dark:hover:bg-slate-800"
              >
                <ThumbsDown className="h-3.5 w-3.5" /> No
              </button>
            </>
          )}
        </div>

        <button
          type="button"
          onClick={onStartOver}
          className="inline-flex items-center gap-2 rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800 dark:bg-slate-100 dark:text-slate-900 dark:hover:bg-white"
        >
          <RotateCcw className="h-3.5 w-3.5" aria-hidden="true" />
          Start another check
        </button>
      </div>
    </div>
  );
}
