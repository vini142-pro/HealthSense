import type { AvatarState } from '../types/triage';

export interface AvatarProviderProps {
  assistantName: string;
  state: AvatarState;
  /** Normalized mouth opening 0.0 to 1.0 driven by speech synthesis / audio amplitude. */
  amplitude: number;
  provider?: string;
}

const STATE_LABEL: Record<AvatarState, string> = {
  idle: 'Ready to listen',
  listening: 'Listening carefully...',
  thinking: 'Understanding your message...',
  speaking: 'Speaking slowly & clearly...',
};

/**
 * Extensible AvatarProvider wrapper.
 * Renders the local 2D animated SVG avatar ("svg_2d") and defines the interface
 * for swapping in external video-avatar APIs (HeyGen / D-ID / Tavus).
 */
export function VoiceAvatar({
  assistantName,
  state,
  amplitude,
  provider = 'svg_2d',
}: AvatarProviderProps) {
  const mouthHeight =
    state === 'speaking' ? Math.max(4, Math.min(20, 4 + Math.round(amplitude * 16))) : 3;
  const ringColor =
    state === 'listening'
      ? 'ring-rose-400 bg-rose-50 dark:bg-rose-950/30'
      : state === 'speaking'
        ? 'ring-teal-500 bg-teal-50 dark:bg-teal-950/30'
        : state === 'thinking'
          ? 'ring-amber-400 bg-amber-50 dark:bg-amber-950/30'
          : 'ring-slate-300 bg-slate-50 dark:bg-slate-800';

  return (
    <div className="flex flex-col items-center gap-2" data-avatar-provider={provider}>
      <div
        className={`relative flex h-32 w-32 items-center justify-center rounded-full ring-4 transition-all ${ringColor}`}
        aria-label={`${assistantName} avatar (${STATE_LABEL[state]})`}
      >
        <svg viewBox="0 0 120 120" className="h-28 w-28" aria-hidden="true">
          {/* Warm head */}
          <circle cx="60" cy="60" r="46" fill="#0D9488" />
          <circle cx="60" cy="64" r="38" fill="#FEF3C7" />
          {/* Friendly headset / scarf accent */}
          <path d="M22 58 Q22 20 60 20 Q98 20 98 58" fill="none" stroke="#115E59" strokeWidth="6" />
          {/* Eyes (subtle blink/squint on speaking) */}
          <circle cx="44" cy="54" r={state === 'thinking' ? 3.2 : 4.2} fill="#0F172A" />
          <circle cx="76" cy="54" r={state === 'thinking' ? 3.2 : 4.2} fill="#0F172A" />
          <circle cx="45.5" cy="52.5" r="1.3" fill="#FFFFFF" />
          <circle cx="77.5" cy="52.5" r="1.3" fill="#FFFFFF" />
          {/* Cheeks */}
          <circle cx="35" cy="66" r="5" fill="#FCA5A5" opacity="0.45" />
          <circle cx="85" cy="66" r="5" fill="#FCA5A5" opacity="0.45" />
          {/* Lip-sync mouth driven by audio amplitude */}
          {state === 'speaking' ? (
            <ellipse
              cx="60"
              cy="78"
              rx="11"
              ry={mouthHeight / 2}
              fill="#991B1B"
              stroke="#0F172A"
              strokeWidth="1.5"
            />
          ) : state === 'listening' ? (
            <circle cx="60" cy="78" r="4.5" fill="#0F172A" />
          ) : (
            <path
              d="M48 76 Q60 86 72 76"
              fill="none"
              stroke="#0F172A"
              strokeWidth="3"
              strokeLinecap="round"
            />
          )}
        </svg>
      </div>
      <div className="text-center">
        <div className="text-sm font-bold text-slate-900 dark:text-white">{assistantName}</div>
        <div className="text-xs font-medium text-teal-700 dark:text-teal-300" data-testid="avatar-state">
          {STATE_LABEL[state]}
        </div>
      </div>
    </div>
  );
}
