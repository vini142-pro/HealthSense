import { useEffect, useState, type FormEvent } from 'react';
import { Activity, AlertTriangle, PlusCircle } from 'lucide-react';
import { addTimelineCheckIn, fetchTimeline } from '../api/client';
import type { TimelineResponse } from '../types/triage';

interface TimelineTrackerProps {
  sessionId: string;
}

const TREND_BADGE: Record<TimelineResponse['trend'], string> = {
  improving: 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300',
  stable: 'bg-sky-100 text-sky-800 dark:bg-sky-950/60 dark:text-sky-300',
  worsening: 'bg-rose-100 text-rose-800 dark:bg-rose-950/60 dark:text-rose-300',
  insufficient_data: 'bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300',
};

export function TimelineTracker({ sessionId }: TimelineTrackerProps) {
  const [timeline, setTimeline] = useState<TimelineResponse | null>(null);
  const [dayLabel, setDayLabel] = useState('Day 1');
  const [severityScore, setSeverityScore] = useState(4);
  const [tempF, setTempF] = useState('');
  const [statusNote, setStatusNote] = useState<'improving' | 'same' | 'worsening'>('same');
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    let active = true;
    fetchTimeline(sessionId)
      .then((data) => {
        if (active) {
          setTimeline(data);
          setDayLabel(`Day ${data.checkins.length + 1}`);
        }
      })
      .catch(() => {
        // ignore if privacy/ephemeral or unavailable
      });
    return () => {
      active = false;
    };
  }, [sessionId]);

  const handleAddCheckIn = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    try {
      const updated = await addTimelineCheckIn(sessionId, {
        day_label: dayLabel.trim() || `Day ${(timeline?.checkins.length ?? 0) + 1}`,
        severity_score: severityScore,
        temperature_f: tempF ? Number(tempF) : null,
        status_note: statusNote,
      });
      setTimeline(updated);
      setDayLabel(`Day ${updated.checkins.length + 1}`);
      setTempF('');
    } finally {
      setSaving(false);
    }
  };

  const checkins = timeline?.checkins ?? [];
  const width = 360;
  const height = 110;
  const padX = 24;
  const padY = 16;

  const points = checkins.map((item, index) => {
    const x =
      checkins.length <= 1
        ? width / 2
        : padX + (index * (width - padX * 2)) / (checkins.length - 1);
    const y = height - padY - ((item.severity_score - 1) / 9) * (height - padY * 2);
    return { x, y, item };
  });

  const polylinePoints = points.map((p) => `${p.x},${p.y}`).join(' ');

  return (
    <section
      aria-label="Symptom timeline tracker"
      className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Activity className="h-5 w-5 text-teal-600" aria-hidden="true" />
          <div>
            <h2 className="text-base font-bold text-slate-900 dark:text-white">
              Symptom Timeline & Daily Check-Ins
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Track symptom severity (1–10) over time to spot recovery or worsening trends.
            </p>
          </div>
        </div>
        {timeline && (
          <span
            className={`rounded-full px-3 py-1 text-xs font-semibold capitalize ${
              TREND_BADGE[timeline.trend]
            }`}
          >
            Trend: {timeline.trend.replace('_', ' ')}
          </span>
        )}
      </div>

      {timeline?.trend_alert && (
        <div
          role="alert"
          className="mt-3 flex items-start gap-2 rounded-xl border border-rose-300 bg-rose-50 px-3.5 py-2.5 text-xs text-rose-900 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-200"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-rose-600" aria-hidden="true" />
          <span>{timeline.trend_alert}</span>
        </div>
      )}

      <div className="mt-4 grid gap-6 md:grid-cols-2 items-start">
        <form onSubmit={handleAddCheckIn} className="space-y-3 text-xs">
          <div className="grid grid-cols-2 gap-3">
            <label className="block">
              <span className="font-semibold text-slate-700 dark:text-slate-300">Label</span>
              <input
                type="text"
                value={dayLabel}
                onChange={(e) => setDayLabel(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-slate-50 px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
              />
            </label>
            <label className="block">
              <span className="font-semibold text-slate-700 dark:text-slate-300">
                Temp (°F, optional)
              </span>
              <input
                type="number"
                step="0.1"
                min="95"
                max="108"
                placeholder="e.g. 99.8"
                value={tempF}
                onChange={(e) => setTempF(e.target.value)}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-slate-50 px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
              />
            </label>
          </div>

          <label className="block">
            <div className="flex justify-between font-semibold text-slate-700 dark:text-slate-300">
              <span>Severity Score (1 = mild, 10 = severe)</span>
              <span className="text-teal-700 dark:text-teal-300">{severityScore}/10</span>
            </div>
            <input
              type="range"
              min={1}
              max={10}
              value={severityScore}
              onChange={(e) => setSeverityScore(Number(e.target.value))}
              className="mt-1 w-full accent-teal-600"
            />
          </label>

          <div className="flex flex-wrap items-center gap-2">
            {(['improving', 'same', 'worsening'] as const).map((status) => (
              <button
                key={status}
                type="button"
                onClick={() => setStatusNote(status)}
                className={`rounded-lg border px-2.5 py-1 capitalize font-medium ${
                  statusNote === status
                    ? 'border-teal-600 bg-teal-600 text-white'
                    : 'border-slate-200 bg-slate-50 text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200'
                }`}
              >
                {status}
              </button>
            ))}

            <button
              type="submit"
              disabled={saving}
              className="ml-auto inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 font-semibold text-white hover:bg-slate-800 disabled:opacity-50 dark:bg-slate-100 dark:text-slate-900"
            >
              <PlusCircle className="h-3.5 w-3.5" aria-hidden="true" />
              Log check-in
            </button>
          </div>
        </form>

        <div className="rounded-xl border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-800/50">
          {checkins.length === 0 ? (
            <div className="py-6 text-center text-xs text-slate-500 dark:text-slate-400">
              No daily check-ins logged yet. Add today&apos;s check-in to start your severity chart.
            </div>
          ) : (
            <div className="space-y-2">
              <svg
                viewBox={`0 0 ${width} ${height}`}
                className="w-full h-28"
                role="img"
                aria-label="Symptom severity trend chart"
              >
                <line x1={padX} y1={padY} x2={padX} y2={height - padY} stroke="#94a3b8" strokeWidth="1" />
                <line
                  x1={padX}
                  y1={height - padY}
                  x2={width - padX}
                  y2={height - padY}
                  stroke="#94a3b8"
                  strokeWidth="1"
                />
                {points.length > 1 && (
                  <polyline
                    fill="none"
                    stroke="#0d9488"
                    strokeWidth="2.5"
                    points={polylinePoints}
                  />
                )}
                {points.map((p) => (
                  <g key={p.item.id}>
                    <circle cx={p.x} cy={p.y} r="4.5" fill="#0d9488" />
                    <text
                      x={p.x}
                      y={height - 3}
                      textAnchor="middle"
                      fontSize="9"
                      fill="#64748b"
                    >
                      {p.item.day_label}
                    </text>
                  </g>
                ))}
              </svg>
              <div className="flex flex-wrap gap-2 text-[11px] text-slate-600 dark:text-slate-300">
                {checkins.map((item) => (
                  <span key={item.id} className="rounded-md bg-white px-2 py-0.5 dark:bg-slate-900">
                    {item.day_label}: <strong>{item.severity_score}/10</strong>
                    {item.temperature_f ? ` (${item.temperature_f}°F)` : ''}
                  </span>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </section>
  );
}
