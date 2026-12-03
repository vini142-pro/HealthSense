import { ExternalLink, MapPin } from 'lucide-react';
import type { UrgencyLevel } from '../types/triage';

interface NearbyCareFinderProps {
  urgency: UrgencyLevel;
}

export function NearbyCareFinder({ urgency }: NearbyCareFinderProps) {
  const primaryQuery =
    urgency === 'urgent_care_now'
      ? 'emergency+hospital+near+me'
      : urgency === 'see_doctor_soon'
        ? 'urgent+care+clinic+near+me'
        : 'primary+care+clinic+near+me';

  const primaryLabel =
    urgency === 'urgent_care_now'
      ? 'Find Nearest Emergency Room'
      : urgency === 'see_doctor_soon'
        ? 'Find Nearby Urgent Care / Clinic'
        : 'Find Local Primary Care Doctor';

  return (
    <section
      aria-label="Nearby care finder"
      className="rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900"
    >
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-start gap-3">
          <MapPin className="mt-0.5 h-5 w-5 text-teal-600 shrink-0" aria-hidden="true" />
          <div>
            <h2 className="text-sm font-bold text-slate-900 dark:text-white">
              Nearby Care Finder
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Opens Google Maps in a new tab without storing your location on HealthSense servers.
            </p>
          </div>
        </div>

        <div className="flex flex-wrap gap-2">
          <a
            href={`https://www.google.com/maps/search/?api=1&query=${primaryQuery}`}
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 rounded-xl bg-teal-600 px-3.5 py-2 text-xs font-semibold text-white hover:bg-teal-700"
          >
            {primaryLabel}
            <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
          </a>
          <a
            href="https://www.google.com/maps/search/?api=1&query=24+hour+hospital+emergency+near+me"
            target="_blank"
            rel="noreferrer"
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
          >
            24/7 Emergency Hospitals
            <ExternalLink className="h-3.5 w-3.5" aria-hidden="true" />
          </a>
        </div>
      </div>
    </section>
  );
}
