import { AlertTriangle } from 'lucide-react';

interface DisclaimerBannerProps {
  emergencyNumber: string;
  compact?: boolean;
}

export function DisclaimerBanner({ emergencyNumber, compact = false }: DisclaimerBannerProps) {
  return (
    <div
      role="note"
      aria-label="Medical disclaimer"
      className={`rounded-xl border border-amber-300/80 bg-amber-50/90 text-amber-950 dark:border-amber-700/70 dark:bg-amber-950/40 dark:text-amber-100 ${
        compact ? 'px-3.5 py-2.5 text-xs' : 'p-4 text-sm'
      }`}
    >
      <div className="flex items-start gap-2.5">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600 dark:text-amber-400" aria-hidden="true" />
        <p className="leading-relaxed">
          <strong className="font-semibold">This is not a medical diagnosis.</strong> HealthSense provides
          general symptom understanding and care guidance only. In a medical emergency, call{' '}
          <span className="font-semibold underline decoration-amber-500/60">{emergencyNumber}</span>{' '}
          immediately.
        </p>
      </div>
    </div>
  );
}
