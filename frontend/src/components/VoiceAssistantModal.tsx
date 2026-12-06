import { useEffect, useRef, useState, type FormEvent } from 'react';
import {
  CheckSquare,
  Mic,
  PhoneCall,
  RotateCcw,
  Send,
  ShieldAlert,
  Square,
  Volume2,
  VolumeX,
  X,
} from 'lucide-react';
import { sendVoiceChatTurn, transcribeVoice } from '../api/client';
import type {
  AvatarState,
  FamilyProfile,
  RedFlagResult,
  TriageResult,
  VoiceChatResponse,
} from '../types/triage';
import { VoiceAvatar } from './VoiceAvatar';

interface VoiceAssistantModalProps {
  assistantName?: string;
  emergencyNumber: string;
  selectedProfile: FamilyProfile | null;
  onEmergencyTriggered: (redFlag: RedFlagResult, result: TriageResult | null) => void;
  onClose: () => void;
}

interface ChatTurn {
  role: 'user' | 'assistant';
  text: string;
}

const DEFAULT_GREETING =
  'Namaste! I am Sehat Saathi, an AI health assistant, NOT a doctor. You can speak in Hindi, English, or Hinglish — describe your symptoms, find a doctor, or say Call family.';

export function VoiceAssistantModal({
  assistantName = 'Sehat Saathi',
  emergencyNumber,
  selectedProfile,
  onEmergencyTriggered,
  onClose,
}: VoiceAssistantModalProps) {
  const [conversationId, setConversationId] = useState<string | null>(null);
  const [languagePref, setLanguagePref] = useState<string>('auto');
  const [slowMode, setSlowMode] = useState(true);
  const [muted, setMuted] = useState(false);

  const [avatarState, setAvatarState] = useState<AvatarState>('idle');
  const [amplitude, setAmplitude] = useState(0);
  const [listening, setListening] = useState(false);

  const [typedInput, setTypedInput] = useState('');
  const [turns, setTurns] = useState<ChatTurn[]>([{ role: 'assistant', text: DEFAULT_GREETING }]);
  const [lastResponse, setLastResponse] = useState<VoiceChatResponse | null>(null);
  const [error, setError] = useState<string | null>(null);

  const lipSyncTimerRef = useRef<number | null>(null);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const recognitionRef = useRef<{ stop: () => void } | null>(null);

  const stopSpeechAndLipSync = () => {
    if (lipSyncTimerRef.current !== null) {
      window.clearInterval(lipSyncTimerRef.current);
      lipSyncTimerRef.current = null;
    }
    setAmplitude(0);
    if (typeof window !== 'undefined' && 'speechSynthesis' in window) {
      window.speechSynthesis.cancel();
    }
  };

  useEffect(() => {
    return () => {
      stopSpeechAndLipSync();
      try {
        recognitionRef.current?.stop();
      } catch {
        // ignore cleanup error
      }
    };
  }, []);

  const speakText = (text: string, locale = 'en-IN') => {
    stopSpeechAndLipSync();
    if (muted) {
      setAvatarState('idle');
      return;
    }
    setAvatarState('speaking');
    lipSyncTimerRef.current = window.setInterval(() => {
      setAmplitude(0.25 + Math.random() * 0.75);
    }, 120);

    if (
      typeof window !== 'undefined' &&
      'speechSynthesis' in window &&
      typeof SpeechSynthesisUtterance !== 'undefined'
    ) {
      const utter = new SpeechSynthesisUtterance(text);
      utter.lang = locale;
      utter.rate = slowMode ? 0.75 : 0.95;
      utter.onend = () => {
        stopSpeechAndLipSync();
        setAvatarState('idle');
      };
      utter.onerror = () => {
        stopSpeechAndLipSync();
        setAvatarState('idle');
      };
      window.speechSynthesis.speak(utter);
    } else {
      window.setTimeout(() => {
        stopSpeechAndLipSync();
        setAvatarState('idle');
      }, 900);
    }
  };

  const handleSendMessage = async (text: string) => {
    const cleaned = text.trim();
    setError(null);
    setTurns((prev) => [...prev, { role: 'user', text: cleaned || '(unclear voice audio)' }]);
    setAvatarState('thinking');

    try {
      const res = await sendVoiceChatTurn({
        transcript: cleaned,
        conversation_id: conversationId,
        preferred_language: languagePref === 'auto' ? null : languagePref,
        emergency_number: emergencyNumber,
        profile_id: selectedProfile?.id ?? null,
      });
      setConversationId(res.conversation_id);
      setLastResponse(res);
      setTurns((prev) => [...prev, { role: 'assistant', text: res.reply_text }]);

      if (res.is_emergency || res.action === 'trigger_emergency') {
        stopSpeechAndLipSync();
        const rf: RedFlagResult = res.red_flag ?? {
          is_emergency: true,
          matched_rules: [],
          message: res.reply_text,
        };
        onEmergencyTriggered(rf, res.triage_result);
        return;
      }

      speakText(res.reply_text, res.tts_locale);
    } catch (err) {
      setAvatarState('idle');
      setError(err instanceof Error ? err.message : 'Unable to reach Sehat Saathi.');
    }
  };

  const handleTapMic = async () => {
    if (listening) {
      setListening(false);
      setAvatarState('idle');
      try {
        recognitionRef.current?.stop();
        if (mediaRecorderRef.current && mediaRecorderRef.current.state !== 'inactive') {
          mediaRecorderRef.current.stop();
        }
      } catch {
        // ignore stop error
      }
      return;
    }

    setError(null);
    // Prefer browser Web Speech API first if available for real-time Hindi/English/Hinglish voice recognition
    const SpeechRec =
      typeof window !== 'undefined'
        ? (
            window as unknown as {
              SpeechRecognition?: new () => {
                lang: string;
                interimResults: boolean;
                onresult: (e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void;
                onerror: () => void;
                onend: () => void;
                start: () => void;
                stop: () => void;
              };
              webkitSpeechRecognition?: new () => {
                lang: string;
                interimResults: boolean;
                onresult: (e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void;
                onerror: () => void;
                onend: () => void;
                start: () => void;
                stop: () => void;
              };
            }
          ).SpeechRecognition ||
          (
            window as unknown as {
              webkitSpeechRecognition?: new () => {
                lang: string;
                interimResults: boolean;
                onresult: (e: { results: ArrayLike<ArrayLike<{ transcript: string }>> }) => void;
                onerror: () => void;
                onend: () => void;
                start: () => void;
                stop: () => void;
              };
            }
          ).webkitSpeechRecognition
        : undefined;

    if (SpeechRec) {
      try {
        const rec = new SpeechRec();
        rec.lang = languagePref === 'hi' ? 'hi-IN' : 'en-IN';
        rec.interimResults = false;
        recognitionRef.current = rec;
        setListening(true);
        setAvatarState('listening');
        rec.onresult = (event) => {
          const spoken = event.results[0]?.[0]?.transcript ?? '';
          setListening(false);
          handleSendMessage(spoken);
        };
        rec.onerror = () => {
          setListening(false);
          setAvatarState('idle');
          handleSendMessage('');
        };
        rec.onend = () => {
          setListening(false);
        };
        rec.start();
        return;
      } catch {
        // fall through to Whisper MediaRecorder upload
      }
    }

    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      setError('Microphone not available in this browser — type or tap a quick button below.');
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      const chunks: Blob[] = [];
      recorder.ondataavailable = (e) => {
        if (e.data.size > 0) chunks.push(e.data);
      };
      recorder.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        setListening(false);
        setAvatarState('thinking');
        try {
          const blob = new Blob(chunks, { type: recorder.mimeType || 'audio/webm' });
          const stt = await transcribeVoice(blob);
          await handleSendMessage(stt.transcript || '');
        } catch {
          await handleSendMessage('');
        }
      };
      mediaRecorderRef.current = recorder;
      recorder.start();
      setListening(true);
      setAvatarState('listening');
    } catch {
      setError('Microphone permission denied. Use the large text box or quick buttons below.');
    }
  };

  const handleTypedSubmit = (e: FormEvent) => {
    e.preventDefault();
    if (!typedInput.trim()) return;
    const msg = typedInput;
    setTypedInput('');
    handleSendMessage(msg);
  };

  const quickActions = [
    'Kal se bukhaar aur khansi hai',
    'मुझे पेट में दर्द है',
    'Find doctor',
    'What to carry',
    'Call family',
  ];

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label={`${assistantName} voice health assistant`}
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/70 p-2 sm:p-4"
    >
      <div className="w-full max-w-2xl max-h-[94vh] overflow-y-auto rounded-3xl border-2 border-teal-500 bg-white p-5 sm:p-7 shadow-2xl dark:bg-slate-900 space-y-5">
        {/* Header & Non-doctor identity notice */}
        <div className="flex items-start justify-between gap-3">
          <div>
            <div className="inline-flex items-center gap-2 rounded-full bg-teal-100 px-3 py-1 text-xs font-bold text-teal-900 dark:bg-teal-950 dark:text-teal-200">
              <ShieldAlert className="h-4 w-4" aria-hidden="true" />
              AI Health Assistant — NOT a Doctor
            </div>
            <h2 className="mt-1.5 text-2xl font-extrabold text-slate-900 dark:text-white">
              {assistantName} (Voice Helper)
            </h2>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close Sehat Saathi"
            className="rounded-xl p-2 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="h-6 w-6" />
          </button>
        </div>

        {/* 2D Animated Lip-Sync Avatar + Elder-friendly Controls */}
        <div className="flex flex-col items-center gap-4 rounded-2xl border border-slate-200 bg-slate-50 p-5 dark:border-slate-800 dark:bg-slate-800/50">
          <VoiceAvatar
            assistantName={assistantName}
            state={avatarState}
            amplitude={amplitude}
            provider={lastResponse?.avatar_provider ?? 'svg_2d'}
          />

          <div className="flex flex-wrap items-center justify-center gap-3">
            <button
              type="button"
              onClick={handleTapMic}
              className={`min-h-[56px] inline-flex items-center gap-2.5 rounded-2xl px-6 py-3.5 text-lg font-extrabold text-white shadow-lg transition ${
                listening ? 'bg-rose-600 animate-pulse' : 'bg-teal-600 hover:bg-teal-700'
              }`}
            >
              {listening ? <Square className="h-6 w-6" /> : <Mic className="h-6 w-6" />}
              {listening ? 'Stop Listening' : 'Tap to Speak'}
            </button>

            <button
              type="button"
              onClick={() => speakText(turns[turns.length - 1]?.text || DEFAULT_GREETING, lastResponse?.tts_locale)}
              className="min-h-[56px] inline-flex items-center gap-2 rounded-2xl border-2 border-slate-300 bg-white px-4 py-3 text-base font-bold text-slate-800 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-900 dark:text-white"
            >
              <RotateCcw className="h-5 w-5" aria-hidden="true" />
              Repeat That
            </button>

            <button
              type="button"
              onClick={() => setSlowMode((s) => !s)}
              aria-pressed={slowMode}
              className={`min-h-[56px] rounded-2xl border-2 px-4 py-3 text-base font-bold transition ${
                slowMode
                  ? 'border-indigo-600 bg-indigo-600 text-white'
                  : 'border-slate-300 bg-white text-slate-800 dark:border-slate-700 dark:bg-slate-900 dark:text-white'
              }`}
            >
              {slowMode ? 'Speak Slowly: ON' : 'Speak Slowly: OFF'}
            </button>

            <button
              type="button"
              onClick={() => {
                setMuted((m) => !m);
                stopSpeechAndLipSync();
              }}
              aria-label={muted ? 'Unmute voice output' : 'Mute voice output'}
              className="min-h-[56px] rounded-2xl border-2 border-slate-300 bg-white p-3.5 text-slate-800 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-900 dark:text-white"
            >
              {muted ? <VolumeX className="h-6 w-6" /> : <Volume2 className="h-6 w-6" />}
            </button>
          </div>

          <div className="flex flex-wrap items-center justify-center gap-2 text-xs">
            <label className="font-semibold text-slate-600 dark:text-slate-300">
              Language:
              <select
                aria-label="Voice assistant language"
                value={languagePref}
                onChange={(e) => setLanguagePref(e.target.value)}
                className="ml-2 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 font-semibold text-slate-900 dark:border-slate-700 dark:bg-slate-900 dark:text-white"
              >
                <option value="auto">Auto-Detect (Hindi / Hinglish / English)</option>
                <option value="hi">Hindi (हिन्दी)</option>
                <option value="hinglish">Hinglish</option>
                <option value="en">English</option>
              </select>
            </label>
          </div>
        </div>

        {/* High-contrast Live Captions */}
        <div
          aria-live="polite"
          className="max-h-52 overflow-y-auto rounded-2xl border border-slate-200 bg-slate-50 p-4 space-y-3 dark:border-slate-800 dark:bg-slate-950"
        >
          {turns.map((turn, idx) => (
            <div
              key={`${turn.role}-${idx}`}
              className={`rounded-2xl px-4 py-3 text-base leading-relaxed ${
                turn.role === 'assistant'
                  ? 'bg-teal-50 font-semibold text-slate-900 border border-teal-200 dark:bg-teal-950/50 dark:border-teal-800 dark:text-white'
                  : 'bg-white text-slate-800 border border-slate-200 ml-8 dark:bg-slate-900 dark:border-slate-700 dark:text-slate-100'
              }`}
            >
              <span className="block text-[11px] uppercase tracking-wider text-slate-500 mb-0.5">
                {turn.role === 'assistant' ? assistantName : 'You'}
              </span>
              {turn.text}
            </div>
          ))}
        </div>

        {/* Contextual Checklist or Family Call Buttons */}
        {lastResponse && lastResponse.checklist.length > 0 && (
          <div className="rounded-2xl border border-teal-300 bg-teal-50 p-4 space-y-2 dark:border-teal-800 dark:bg-teal-950/40">
            <div className="flex items-center gap-2 text-sm font-bold text-slate-900 dark:text-white">
              <CheckSquare className="h-4 w-4 text-teal-600" />
              What to Carry Checklist
            </div>
            <ul className="list-disc pl-5 text-sm space-y-1 text-slate-800 dark:text-slate-200">
              {lastResponse.checklist.map((item) => (
                <li key={item}>{item}</li>
              ))}
            </ul>
          </div>
        )}

        {lastResponse && lastResponse.contacts.length > 0 && (
          <div className="flex flex-wrap gap-2">
            {lastResponse.contacts.map((c) => (
              <a
                key={c.id}
                href={`tel:${c.phone_e164}`}
                className="inline-flex items-center gap-2 rounded-2xl bg-emerald-600 px-5 py-3 text-base font-bold text-white hover:bg-emerald-700"
              >
                <PhoneCall className="h-5 w-5" />
                Call {c.name} ({c.relation})
              </a>
            ))}
          </div>
        )}

        {error && (
          <div
            role="alert"
            className="rounded-xl border border-rose-300 bg-rose-50 px-4 py-3 text-sm text-rose-800 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-200"
          >
            {error}
          </div>
        )}

        {/* Suggested replies + Elder-friendly quick chips */}
        <div className="flex flex-wrap gap-2">
          {(lastResponse?.suggested_replies.length ? lastResponse.suggested_replies : quickActions).map(
            (chip) => (
              <button
                key={chip}
                type="button"
                onClick={() => handleSendMessage(chip)}
                className="rounded-2xl border-2 border-slate-300 bg-slate-50 px-4 py-2.5 text-sm font-bold text-slate-800 hover:border-teal-500 hover:bg-teal-50 dark:border-slate-700 dark:bg-slate-800 dark:text-white"
              >
                {chip}
              </button>
            ),
          )}
        </div>

        {/* Accessible large-text fallback input */}
        <form onSubmit={handleTypedSubmit} className="flex gap-2">
          <input
            type="text"
            aria-label="Or type your message for Sehat Saathi"
            placeholder="Or type here in Hindi, Hinglish, or English..."
            value={typedInput}
            onChange={(e) => setTypedInput(e.target.value)}
            className="flex-1 rounded-2xl border-2 border-slate-300 bg-slate-50 px-4 py-3 text-base text-slate-900 focus:border-teal-500 focus:outline-none dark:border-slate-700 dark:bg-slate-800 dark:text-white"
          />
          <button
            type="submit"
            disabled={!typedInput.trim()}
            aria-label="Send voice message"
            className="inline-flex items-center gap-2 rounded-2xl bg-teal-600 px-5 py-3 text-base font-bold text-white hover:bg-teal-700 disabled:opacity-50"
          >
            <Send className="h-5 w-5" />
            Send
          </button>
        </form>
      </div>
    </div>
  );
}
