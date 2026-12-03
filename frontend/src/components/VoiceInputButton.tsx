import { useRef, useState } from 'react';
import { Loader2, Mic, Square } from 'lucide-react';
import { transcribeVoice } from '../api/client';

interface VoiceInputButtonProps {
  disabled?: boolean;
  onTranscript: (text: string) => void;
  onError: (message: string) => void;
}

export function VoiceInputButton({ disabled, onTranscript, onError }: VoiceInputButtonProps) {
  const [recording, setRecording] = useState(false);
  const [transcribing, setTranscribing] = useState(false);
  const mediaRecorderRef = useRef<MediaRecorder | null>(null);
  const chunksRef = useRef<Blob[]>([]);

  const startRecording = async () => {
    if (!navigator.mediaDevices?.getUserMedia || typeof MediaRecorder === 'undefined') {
      onError('Voice recording is not supported in this browser environment.');
      return;
    }

    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const recorder = new MediaRecorder(stream);
      chunksRef.current = [];

      recorder.ondataavailable = (event) => {
        if (event.data.size > 0) {
          chunksRef.current.push(event.data);
        }
      };

      recorder.onstop = async () => {
        stream.getTracks().forEach((track) => track.stop());
        const blob = new Blob(chunksRef.current, { type: recorder.mimeType || 'audio/webm' });
        setTranscribing(true);
        try {
          const { transcript } = await transcribeVoice(blob);
          if (transcript) {
            onTranscript(transcript);
          }
        } catch (err) {
          onError(err instanceof Error ? err.message : 'Unable to transcribe recording.');
        } finally {
          setTranscribing(false);
        }
      };

      mediaRecorderRef.current = recorder;
      recorder.start();
      setRecording(true);
    } catch {
      onError('Microphone access was denied or unavailable.');
    }
  };

  const stopRecording = () => {
    if (mediaRecorderRef.current && recording) {
      mediaRecorderRef.current.stop();
      setRecording(false);
    }
  };

  return (
    <button
      type="button"
      disabled={disabled || transcribing}
      onClick={recording ? stopRecording : startRecording}
      aria-label={recording ? 'Stop voice recording' : 'Record symptoms by voice'}
      className={`inline-flex items-center gap-1.5 rounded-xl border px-3.5 py-2 text-xs font-semibold transition focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500 ${
        recording
          ? 'border-rose-500 bg-rose-600 text-white animate-pulse'
          : 'border-slate-200 bg-slate-50 text-slate-700 hover:border-teal-400 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200'
      }`}
    >
      {transcribing ? (
        <>
          <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
          Transcribing...
        </>
      ) : recording ? (
        <>
          <Square className="h-3.5 w-3.5" aria-hidden="true" />
          Stop recording
        </>
      ) : (
        <>
          <Mic className="h-3.5 w-3.5 text-teal-600" aria-hidden="true" />
          Voice input
        </>
      )}
    </button>
  );
}
