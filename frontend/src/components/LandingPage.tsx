import { ArrowRight, ClipboardList, Mic, ShieldAlert, Sparkles } from 'lucide-react';
import { DisclaimerBanner } from './DisclaimerBanner';

interface LandingPageProps {
  emergencyNumber: string;
  onStartCheck: () => void;
  onOpenVoiceAssistant?: () => void;
}

export function LandingPage({
  emergencyNumber,
  onStartCheck,
  onOpenVoiceAssistant,
}: LandingPageProps) {
  return (
    <div className="space-y-8">
      <section className="rounded-3xl border border-slate-200 bg-white p-6 sm:p-10 shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="max-w-2xl space-y-5">
          <div className="inline-flex items-center gap-2 rounded-full bg-teal-50 px-3.5 py-1 text-xs font-semibold text-teal-700 dark:bg-teal-950/60 dark:text-teal-300">
            <ShieldAlert className="h-3.5 w-3.5" aria-hidden="true" />
            Safety-First Symptom Understanding (English + Hinglish)
          </div>

          <h1 className="text-3xl sm:text-4xl font-bold tracking-tight text-slate-900 dark:text-white">
            Understand your symptoms and know what level of care to seek.
          </h1>

          <p className="text-base text-slate-600 dark:text-slate-300 leading-relaxed">
            Describe how you feel in everyday English or Hinglish. Our deterministic red-flag safety
            check runs first, followed by smart follow-up questions, urgency guidance, and a structured
            doctor-visit summary.
          </p>

          <DisclaimerBanner emergencyNumber={emergencyNumber} />

          <div className="pt-2 flex flex-wrap gap-3">
            <button
              type="button"
              onClick={onStartCheck}
              className="inline-flex items-center gap-2 rounded-xl bg-teal-600 px-6 py-3.5 text-base font-semibold text-white shadow-sm hover:bg-teal-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 focus-visible:ring-offset-2 dark:focus-visible:ring-offset-slate-900 transition"
            >
              Start symptom check
              <ArrowRight className="h-4 w-4" aria-hidden="true" />
            </button>
            {onOpenVoiceAssistant && (
              <button
                type="button"
                onClick={onOpenVoiceAssistant}
                className="inline-flex items-center gap-2 rounded-xl border-2 border-teal-600 bg-teal-50 px-5 py-3.5 text-base font-semibold text-teal-800 hover:bg-teal-100 dark:bg-teal-950/40 dark:text-teal-200 dark:hover:bg-teal-950/60 transition"
              >
                <Mic className="h-4 w-4" aria-hidden="true" />
                Talk to Sehat Saathi (Voice)
              </button>
            )}
          </div>
        </div>
      </section>

      <section aria-label="How HealthSense works" className="grid gap-4 sm:grid-cols-3">
        <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <ShieldAlert className="h-6 w-6 text-rose-500 mb-3" aria-hidden="true" />
          <h2 className="font-semibold text-slate-900 dark:text-white">1. Instant Red-Flag Screen</h2>
          <p className="mt-1.5 text-sm text-slate-600 dark:text-slate-400">
            Rule-based emergency checks run before AI reasoning to immediately surface urgent warning
            signs.
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <Sparkles className="h-6 w-6 text-teal-600 mb-3" aria-hidden="true" />
          <h2 className="font-semibold text-slate-900 dark:text-white">2. Targeted Follow-Ups</h2>
          <p className="mt-1.5 text-sm text-slate-600 dark:text-slate-400">
            Quick-tap cards gather missing details like fever, age group, breathing, and duration.
          </p>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <ClipboardList className="h-6 w-6 text-indigo-500 mb-3" aria-hidden="true" />
          <h2 className="font-semibold text-slate-900 dark:text-white">3. Clear Urgency & Summary</h2>
          <p className="mt-1.5 text-sm text-slate-600 dark:text-slate-400">
            Receive non-diagnostic likelihood guidance, safe next steps, and a doctor-ready summary.
          </p>
        </div>
      </section>
    </div>
  );
}
