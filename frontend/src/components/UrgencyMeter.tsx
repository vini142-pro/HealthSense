import type { UrgencyLevel } from '../types/triage';

interface UrgencyMeterProps {
  urgency: UrgencyLevel;
  label: string;
}

const STYLES: Record<
  UrgencyLevel,
  { badge: string; bar: string; fill: string; description: string }
> = {
  self_care: {
    badge: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300',
    bar: 'w-1/3 bg-emerald-500',
    fill: 'border-emerald-200 dark:border-emerald-800/70',
    description: 'Symptoms appear mild without red flags. Rest, hydrate, and monitor closely.',
  },
  see_doctor_soon: {
    badge: 'bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300',
    bar: 'w-2/3 bg-amber-500',
    fill: 'border-amber-200 dark:border-amber-800/70',
    description: 'Recommend booking a medical appointment within 24-48 hours.',
  },
  urgent_care_now: {
    badge: 'bg-rose-100 text-rose-800 dark:bg-rose-950/60 dark:text-rose-300',
    bar: 'w-full bg-rose-600',
    fill: 'border-rose-300 dark:border-rose-800/70',
    description: 'Seek urgent or emergency medical care right away.',
  },
};

export function UrgencyMeter({ urgency, label }: UrgencyMeterProps) {
  const style = STYLES[urgency];
  return (
    <div
      className={`rounded-2xl border bg-white p-5 dark:bg-slate-900 ${style.fill}`}
      aria-label={`Urgency level: ${label}`}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="text-xs font-semibold uppercase tracking-wide text-slate-500 dark:text-slate-400">
          Recommended Urgency
        </span>
        <span className={`rounded-full px-3 py-1 text-xs font-bold ${style.badge}`}>{label}</span>
      </div>

      <div className="mt-3 h-3 w-full overflow-hidden rounded-full bg-slate-100 dark:bg-slate-800">
        <div className={`h-full rounded-full transition-all ${style.bar}`} />
      </div>

      <div className="mt-2 flex justify-between text-[11px] font-medium text-slate-500 dark:text-slate-400">
        <span>Self-care</span>
        <span>See a doctor soon</span>
        <span>Urgent care now</span>
      </div>

      <p className="mt-3 text-sm text-slate-700 dark:text-slate-300">{style.description}</p>
    </div>
  );
}
