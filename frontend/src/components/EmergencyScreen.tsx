import { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertOctagon,
  Ambulance,
  Ban,
  Building2,
  ExternalLink,
  MapPin,
  PhoneCall,
  RotateCcw,
  ShieldCheck,
  Users,
  Volume2,
  VolumeX,
} from 'lucide-react';
import {
  cancelEmergencyMode,
  fetchNearestEmergencyHospitals,
  requestSimulatedAmbulance,
  triggerEmergencyMode,
} from '../api/client';
import type {
  AmbulanceDispatchResponse,
  EmergencyTriggerResponse,
  FamilyProfile,
  NearbyHospitalItem,
  NotifiedContactItem,
  RedFlagResult,
  TriageResult,
} from '../types/triage';

interface EmergencyScreenProps {
  redFlag: RedFlagResult;
  result: TriageResult | null;
  emergencyNumber: string;
  sessionId?: string | null;
  selectedProfile?: FamilyProfile | null;
  onViewSummary?: () => void;
  onStartOver: () => void;
}

type EmergencyRegion = 'IN' | 'US' | 'UK' | 'GLOBAL';

const REGION_CONFIG: Record<
  EmergencyRegion,
  { label: string; primary: string; ambulance: string }
> = {
  IN: { label: 'India (112 / Ambulance 108)', primary: '112', ambulance: '108' },
  US: { label: 'US / Canada (911)', primary: '911', ambulance: '911' },
  UK: { label: 'UK (999)', primary: '999', ambulance: '999' },
  GLOBAL: { label: 'Default / International (112)', primary: '112', ambulance: '112' },
};

function detectInitialRegion(emergencyNumber: string): EmergencyRegion {
  const num = emergencyNumber.toLowerCase().trim();
  if (num.includes('108')) return 'IN';
  if (num.includes('999')) return 'UK';
  if (num === '911' || (num.includes('911') && !num.includes('112'))) return 'US';
  if (num === '112') return 'GLOBAL';
  if (typeof navigator !== 'undefined') {
    const lang = (navigator.language || '').toLowerCase();
    if (lang.endsWith('-in') || lang.startsWith('hi')) return 'IN';
    if (lang.endsWith('-us') || lang.endsWith('-ca')) return 'US';
    if (lang.endsWith('-gb')) return 'UK';
  }
  return 'GLOBAL';
}

export function EmergencyScreen({
  redFlag,
  result,
  emergencyNumber,
  sessionId,
  selectedProfile,
  onViewSummary,
  onStartOver,
}: EmergencyScreenProps) {
  const [region, setRegion] = useState<EmergencyRegion>(() => detectInitialRegion(emergencyNumber));
  const [countdown, setCountdown] = useState<number>(10);
  const [cancelled, setCancelled] = useState(false);
  const [dialTriggered, setDialTriggered] = useState(false);
  const [voiceMuted, setVoiceMuted] = useState(false);

  const [coords, setCoords] = useState<{ lat: number; lng: number } | null>(null);
  const [locationStatus, setLocationStatus] = useState<string>('Detecting location...');
  const [triggerData, setTriggerData] = useState<EmergencyTriggerResponse | null>(null);
  const [hospitals, setHospitals] = useState<NearbyHospitalItem[]>([]);
  const [contactsNotified, setContactsNotified] = useState<NotifiedContactItem[]>([]);

  const [ambulanceLoading, setAmbulanceLoading] = useState(false);
  const [ambulanceDispatch, setAmbulanceDispatch] = useState<AmbulanceDispatchResponse | null>(null);

  const dialAnchorRef = useRef<HTMLAnchorElement | null>(null);
  const triggeredOnceRef = useRef(false);

  const regionNumbers = useMemo(() => REGION_CONFIG[region], [region]);
  const displayPrimary = regionNumbers.primary;
  const displayAmbulance = regionNumbers.ambulance;

  // Voice read-aloud on mount (safely guarded for browsers without Web Speech API)
  const speakAlert = (muted: boolean) => {
    if (
      typeof window === 'undefined' ||
      !('speechSynthesis' in window) ||
      typeof SpeechSynthesisUtterance === 'undefined'
    ) {
      return;
    }
    window.speechSynthesis.cancel();
    if (muted) return;
    const text = `Urgent medical emergency detected. Call ${regionNumbers.primary} immediately or go to the nearest emergency room. Press Cancel within 10 seconds to stop the dial prompt.`;
    const utter = new SpeechSynthesisUtterance(text);
    utter.rate = 0.95;
    window.speechSynthesis.speak(utter);
  };

  useEffect(() => {
    speakAlert(false);
    return () => {
      if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
        window.speechSynthesis.cancel();
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // 10-second visible countdown -> activates tel: prompt unless cancelled
  useEffect(() => {
    if (cancelled || dialTriggered) return;
    if (countdown <= 0) {
      setDialTriggered(true);
      try {
        dialAnchorRef.current?.focus();
      } catch {
        // ignore focus issues
      }
      return;
    }
    const timer = window.setTimeout(() => {
      setCountdown((prev) => Math.max(0, prev - 1));
    }, 1000);
    return () => window.clearTimeout(timer);
  }, [countdown, cancelled, dialTriggered]);

  // Simultaneous location + emergency backend dispatch (never blocks UI render)
  useEffect(() => {
    if (triggeredOnceRef.current) return;
    triggeredOnceRef.current = true;

    const safeReason =
      redFlag.matched_rules.map((r) => r.rule_id).join(',') ||
      (result?.urgency === 'urgent_care_now' ? 'urgent_care_now' : 'red_flag');

    const runTrigger = (lat: number | null, lng: number | null) => {
      triggerEmergencyMode({
        session_id: sessionId ?? null,
        profile_id: selectedProfile?.id ?? null,
        trigger_reason: safeReason,
        region,
        lat,
        lng,
        notify_contacts: true,
      })
        .then((res) => {
          setTriggerData(res);
          setHospitals(Array.isArray(res.hospitals) ? res.hospitals : []);
          setContactsNotified(Array.isArray(res.contacts_notified) ? res.contacts_notified : []);
        })
        .catch(() => {
          // Offline / standalone fallback: still render local emergency controls cleanly
        });
    };

    if (typeof navigator !== 'undefined' && navigator.geolocation) {
      navigator.geolocation.getCurrentPosition(
        (pos) => {
          const lat = pos.coords.latitude;
          const lng = pos.coords.longitude;
          setCoords({ lat, lng });
          setLocationStatus(`GPS locked (${lat.toFixed(3)}, ${lng.toFixed(3)})`);
          runTrigger(lat, lng);
        },
        () => {
          setLocationStatus('Using regional approximate hospital fallback');
          runTrigger(null, null);
        },
        { timeout: 3000, maximumAge: 60000 },
      );
    } else {
      setLocationStatus('Using regional approximate hospital fallback');
      runTrigger(null, null);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleRegionChange = async (nextRegion: EmergencyRegion) => {
    setRegion(nextRegion);
    try {
      const updated = await fetchNearestEmergencyHospitals({
        region: nextRegion,
        lat: coords?.lat ?? null,
        lng: coords?.lng ?? null,
      });
      if (Array.isArray(updated)) {
        setHospitals(updated);
      }
    } catch {
      // ignore offline hospital refresh failure
    }
  };

  const handleCancelCountdown = async () => {
    setCancelled(true);
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      window.speechSynthesis.cancel();
    }
    if (triggerData?.event_id) {
      await cancelEmergencyMode(triggerData.event_id).catch(() => undefined);
    }
  };

  const handleToggleVoice = () => {
    const nextMuted = !voiceMuted;
    setVoiceMuted(nextMuted);
    speakAlert(nextMuted);
  };

  const handleRequestAmbulance = async () => {
    setAmbulanceLoading(true);
    try {
      const resp = await requestSimulatedAmbulance({
        event_id: triggerData?.event_id ?? null,
        region,
        lat: coords?.lat ?? null,
        lng: coords?.lng ?? null,
      });
      setAmbulanceDispatch(resp);
    } finally {
      setAmbulanceLoading(false);
    }
  };

  return (
    <section
      role="alert"
      aria-live="assertive"
      aria-label="Emergency medical alert"
      className="fixed inset-0 z-50 overflow-y-auto bg-rose-700 p-4 sm:p-8 text-white"
    >
      <div className="mx-auto max-w-4xl space-y-6">
        {/* Top banner */}
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="flex items-start gap-4">
            <div className="flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl bg-white/20">
              <AlertOctagon className="h-10 w-10 text-white" aria-hidden="true" />
            </div>
            <div>
              <span className="inline-block rounded-full bg-white px-3 py-1 text-xs font-extrabold uppercase tracking-wider text-rose-800">
                Emergency Mode Activated
              </span>
              <h1 className="mt-2 text-2xl sm:text-4xl font-extrabold tracking-tight">
                Seek Immediate Emergency Medical Care
              </h1>
              <p className="mt-2 text-base sm:text-lg text-rose-50 leading-relaxed">
                {redFlag.message}
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={handleToggleVoice}
              aria-label={voiceMuted ? 'Read alert aloud' : 'Mute voice alert'}
              className="inline-flex items-center gap-1.5 rounded-xl bg-white/20 px-3.5 py-2 text-xs font-bold text-white hover:bg-white/30"
            >
              {voiceMuted ? <VolumeX className="h-4 w-4" /> : <Volume2 className="h-4 w-4" />}
              {voiceMuted ? 'Unmute Voice' : 'Voice On'}
            </button>

            <select
              aria-label="Emergency region override"
              value={region}
              onChange={(e) => handleRegionChange(e.target.value as EmergencyRegion)}
              className="rounded-xl border border-white/30 bg-rose-900 px-3 py-2 text-xs font-bold text-white focus:outline-none"
            >
              {Object.entries(REGION_CONFIG).map(([key, cfg]) => (
                <option key={key} value={key}>
                  {cfg.label}
                </option>
              ))}
            </select>
          </div>
        </div>

        {/* 10-second countdown + Big CANCEL + Tap-to-Call tel: links */}
        <div className="rounded-3xl border-2 border-white/30 bg-rose-950/60 p-5 sm:p-6 space-y-4 shadow-xl">
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-center gap-3">
              <PhoneCall className="h-8 w-8 text-white" aria-hidden="true" />
              <div>
                <div className="text-xs font-bold uppercase tracking-wider text-rose-200">
                  Regional Emergency Number
                </div>
                <div className="text-3xl sm:text-4xl font-black">{displayPrimary}</div>
                {emergencyNumber !== displayPrimary && (
                  <div className="text-xs text-rose-200">Configured preset: {emergencyNumber}</div>
                )}
              </div>
            </div>

            {!cancelled && !dialTriggered ? (
              <div className="flex flex-wrap items-center gap-3">
                <div className="rounded-2xl bg-white/15 px-4 py-2 text-center">
                  <div className="text-[11px] uppercase tracking-wider text-rose-200">
                    Dial prompt in
                  </div>
                  <div className="text-2xl font-black" data-testid="emergency-countdown">
                    {countdown}s
                  </div>
                </div>
                <button
                  type="button"
                  onClick={handleCancelCountdown}
                  className="inline-flex items-center gap-2 rounded-2xl bg-white px-6 py-4 text-base font-black text-rose-800 shadow-lg hover:bg-rose-50 focus:outline-none focus-visible:ring-4 focus-visible:ring-white"
                >
                  <Ban className="h-5 w-5" aria-hidden="true" />
                  CANCEL
                </button>
              </div>
            ) : cancelled ? (
              <div className="rounded-2xl border border-emerald-300/60 bg-emerald-950/60 px-4 py-2.5 text-sm font-bold text-emerald-100">
                Auto-dial prompt cancelled. Use the tap-to-call buttons below if needed.
              </div>
            ) : (
              <div className="rounded-2xl bg-amber-400 px-4 py-2 text-sm font-extrabold text-slate-950">
                Countdown complete — Tap Call {displayPrimary} below to place call
              </div>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-3">
            <a
              ref={dialAnchorRef}
              href={`tel:${displayPrimary}`}
              className="inline-flex items-center gap-2 rounded-2xl bg-white px-6 py-3.5 text-base font-extrabold text-rose-800 shadow hover:bg-rose-50 focus:outline-none focus-visible:ring-4 focus-visible:ring-white"
            >
              <PhoneCall className="h-5 w-5" aria-hidden="true" />
              Tap to Call {displayPrimary}
            </a>

            {displayAmbulance !== displayPrimary && (
              <a
                href={`tel:${displayAmbulance}`}
                className="inline-flex items-center gap-2 rounded-2xl border-2 border-white bg-rose-800 px-5 py-3 text-sm font-extrabold text-white hover:bg-rose-900"
              >
                <Ambulance className="h-4 w-4" aria-hidden="true" />
                Call Ambulance {displayAmbulance}
              </a>
            )}
          </div>

          <p className="text-xs text-rose-100">
            Note: Web browsers cannot silently place emergency phone calls. Tap the call button above
            to launch your device phone dialer immediately.
          </p>
        </div>

        {/* Red flags & Immediate safety steps */}
        <div className="grid gap-4 md:grid-cols-2">
          {redFlag.matched_rules.length > 0 && (
            <div className="rounded-2xl bg-white/10 p-5 space-y-2.5">
              <h2 className="text-sm font-bold uppercase tracking-wide text-rose-100">
                Warning signs detected
              </h2>
              <ul className="space-y-2 text-sm">
                {redFlag.matched_rules.map((rule) => (
                  <li key={rule.rule_id} className="rounded-xl bg-rose-950/40 p-3">
                    <div className="font-semibold">{rule.description}</div>
                    <div className="text-rose-100 text-xs mt-1">{rule.action}</div>
                  </li>
                ))}
              </ul>
            </div>
          )}

          <div className="rounded-2xl bg-white/10 p-5 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-sm font-bold uppercase tracking-wide text-rose-100 flex items-center gap-1.5">
                <Users className="h-4 w-4" aria-hidden="true" />
                Emergency Contacts Notified
              </h2>
              {triggerData?.rate_limited && (
                <span className="rounded-full bg-amber-300 px-2 py-0.5 text-[11px] font-bold text-slate-900">
                  Cooldown Active ({triggerData.cooldown_seconds_remaining}s)
                </span>
              )}
            </div>

            {contactsNotified.length > 0 ? (
              <ul className="space-y-2 text-xs">
                {contactsNotified.map((c) => (
                  <li key={c.contact_id} className="rounded-xl bg-rose-950/40 p-3 space-y-1">
                    <div className="flex items-center justify-between font-bold">
                      <span>
                        {c.name} ({c.relation}) via {c.channel.toUpperCase()}
                      </span>
                      <span className="rounded bg-emerald-500/30 px-2 py-0.5 text-emerald-100">
                        {c.status}
                      </span>
                    </div>
                    <p className="text-rose-100">{c.preview_message}</p>
                  </li>
                ))}
              </ul>
            ) : (
              <p className="text-xs text-rose-100">
                {triggerData?.rate_limited
                  ? 'Recent emergency alert already sent within the cooldown window to avoid duplicate alerts.'
                  : 'No saved emergency contacts were notified (sign in and add Emergency Contacts in Caregiver Profiles to enable automatic alerts).'}
              </p>
            )}
          </div>
        </div>

        {/* Simulated Ambulance + Nearest 3 ER Hospitals */}
        <div className="grid gap-4 md:grid-cols-2">
          <div className="rounded-2xl bg-white/10 p-5 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-sm font-bold uppercase tracking-wide text-rose-100 flex items-center gap-1.5">
                <Ambulance className="h-4 w-4" aria-hidden="true" />
                Ambulance Request
              </h2>
              <span className="rounded-full bg-amber-300 px-2.5 py-0.5 text-[11px] font-extrabold text-slate-950">
                Demo – not a real dispatch
              </span>
            </div>

            {!ambulanceDispatch ? (
              <div className="space-y-3">
                <p className="text-xs text-rose-100">
                  Simulates ambulance dispatch with estimated arrival time via our pluggable
                  AmbulanceProvider interface. For real medical dispatch, dial {displayAmbulance} above.
                </p>
                <button
                  type="button"
                  disabled={ambulanceLoading}
                  onClick={handleRequestAmbulance}
                  className="inline-flex items-center gap-2 rounded-xl bg-white px-4 py-2.5 text-sm font-extrabold text-rose-800 shadow hover:bg-rose-50 disabled:opacity-60"
                >
                  <Ambulance className="h-4 w-4" aria-hidden="true" />
                  {ambulanceLoading ? 'Simulating Dispatch...' : 'Request Ambulance (Demo)'}
                </button>
              </div>
            ) : (
              <div className="rounded-xl bg-rose-950/50 p-3.5 text-xs space-y-2">
                <div className="flex items-center justify-between font-bold">
                  <span>
                    {ambulanceDispatch.vehicle_label} • ETA {ambulanceDispatch.eta_minutes} mins
                  </span>
                  <span className="rounded bg-amber-300 px-2 py-0.5 text-slate-950">
                    {ambulanceDispatch.demo_badge}
                  </span>
                </div>
                <ul className="list-disc pl-4 space-y-1 text-rose-100">
                  {ambulanceDispatch.status_updates.map((msg) => (
                    <li key={msg}>{msg}</li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          <div className="rounded-2xl bg-white/10 p-5 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <h2 className="text-sm font-bold uppercase tracking-wide text-rose-100 flex items-center gap-1.5">
                <Building2 className="h-4 w-4" aria-hidden="true" />
                Nearest 3 Emergency Hospitals
              </h2>
              <span className="inline-flex items-center gap-1 text-[11px] text-rose-100">
                <MapPin className="h-3 w-3" aria-hidden="true" />
                {locationStatus}
              </span>
            </div>

            {hospitals.length === 0 ? (
              <p className="text-xs text-rose-100">
                Loading nearby emergency rooms...
              </p>
            ) : (
              <ul className="space-y-2 text-xs">
                {hospitals.map((h) => (
                  <li
                    key={h.name}
                    className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-rose-950/40 p-3"
                  >
                    <div>
                      <div className="font-bold text-white">
                        {h.name}{' '}
                        <span className="font-normal text-rose-200">({h.distance_km} km)</span>
                      </div>
                      <div className="text-rose-100">{h.address}</div>
                      <div className="text-rose-200">Tel: {h.phone}</div>
                    </div>
                    <div className="flex items-center gap-2">
                      {h.phone !== 'Not listed' && h.phone !== 'Call local directory' && (
                        <a
                          href={`tel:${h.phone}`}
                          className="rounded-lg bg-white/20 px-2.5 py-1.5 font-bold text-white hover:bg-white/30"
                        >
                          Call
                        </a>
                      )}
                      <a
                        href={h.directions_url}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex items-center gap-1 rounded-lg bg-white px-2.5 py-1.5 font-bold text-rose-800 hover:bg-rose-50"
                      >
                        Directions
                        <ExternalLink className="h-3 w-3" aria-hidden="true" />
                      </a>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </div>
        </div>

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
          <p className="inline-flex items-center gap-1.5">
            <ShieldCheck className="h-4 w-4" aria-hidden="true" />
            This is not a medical diagnosis. Rule-based emergency screening ran before AI reasoning.
          </p>
          <div className="flex items-center gap-2">
            {result && onViewSummary && (
              <button
                type="button"
                onClick={onViewSummary}
                className="rounded-xl border border-white/30 bg-white/10 px-4 py-2 text-xs font-semibold text-white hover:bg-white/20"
              >
                View Triage Summary
              </button>
            )}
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
      </div>
    </section>
  );
}
