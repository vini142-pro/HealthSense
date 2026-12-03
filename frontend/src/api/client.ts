import type {
  EphemeralContext,
  EvalReport,
  FamilyProfile,
  FeedbackPayload,
  TimelineResponse,
  TriageAnswerResponse,
  TriageResult,
  TriageStartResponse,
} from '../types/triage';

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? '';

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(init?.headers ?? {}),
    },
  });

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const errBody = await response.json();
      if (typeof errBody?.detail === 'string') {
        detail = errBody.detail;
      }
    } catch {
      // ignore non-JSON error body
    }
    throw new Error(detail);
  }

  return response.json() as Promise<T>;
}

export function startTriage(
  symptomText: string,
  emergencyNumber: string,
  bodyPart?: string | null,
  options?: {
    privacyMode?: boolean;
    profile?: FamilyProfile | null;
  },
): Promise<TriageStartResponse> {
  const privacyMode = Boolean(options?.privacyMode);
  const profile = options?.profile;
  return requestJson<TriageStartResponse>('/api/triage/start', {
    method: 'POST',
    headers: privacyMode ? { 'X-Privacy-Mode': 'true' } : undefined,
    body: JSON.stringify({
      symptom_text: symptomText,
      emergency_number: emergencyNumber,
      body_part: bodyPart || null,
      profile_id: !privacyMode && profile ? profile.id : null,
      profile_age: profile?.age ?? null,
      profile_conditions: profile?.existing_conditions ?? [],
      privacy_mode: privacyMode,
    }),
  });
}

export function submitFollowUpAnswers(
  sessionId: string,
  answers: Record<string, string>,
  options?: {
    privacyMode?: boolean;
    ephemeralContext?: EphemeralContext | null;
  },
): Promise<TriageAnswerResponse> {
  const privacyMode = Boolean(options?.privacyMode);
  return requestJson<TriageAnswerResponse>('/api/triage/answer', {
    method: 'POST',
    headers: privacyMode ? { 'X-Privacy-Mode': 'true' } : undefined,
    body: JSON.stringify({
      session_id: sessionId,
      answers,
      privacy_mode: privacyMode,
      ephemeral_context: options?.ephemeralContext ?? null,
    }),
  });
}

export function submitFeedback(payload: FeedbackPayload): Promise<{ id: number; status: string }> {
  return requestJson('/api/feedback', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function downloadSummaryPdf(
  sessionId: string,
  options?: { privacyMode?: boolean; result?: TriageResult },
): Promise<Blob> {
  const isPrivacy = Boolean(options?.privacyMode) || sessionId.startsWith('priv-');
  const response = isPrivacy && options?.result
    ? await fetch(`${API_BASE}/api/summary/pdf`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(options.result),
      })
    : await fetch(`${API_BASE}/api/summary/${sessionId}/pdf`, {
        method: 'POST',
      });

  if (!response.ok) {
    throw new Error(`Unable to export PDF (${response.status})`);
  }
  return response.blob();
}

export function fetchTimeline(sessionId: string): Promise<TimelineResponse> {
  return requestJson<TimelineResponse>(`/api/timeline/${sessionId}/checkins`);
}

export function addTimelineCheckIn(
  sessionId: string,
  payload: {
    day_label: string;
    severity_score: number;
    temperature_f?: number | null;
    status_note: 'improving' | 'same' | 'worsening';
  },
): Promise<TimelineResponse> {
  return requestJson<TimelineResponse>(`/api/timeline/${sessionId}/checkins`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function listProfiles(): Promise<FamilyProfile[]> {
  return requestJson<FamilyProfile[]>('/api/profiles');
}

export function createProfile(payload: {
  label: string;
  relationship_type: FamilyProfile['relationship_type'];
  age: number | null;
  existing_conditions: string[];
  allergies: string[];
}): Promise<FamilyProfile> {
  return requestJson<FamilyProfile>('/api/profiles', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function deleteProfile(profileId: string): Promise<void> {
  const response = await fetch(`${API_BASE}/api/profiles/${profileId}`, {
    method: 'DELETE',
  });
  if (!response.ok) {
    throw new Error(`Unable to delete profile (${response.status})`);
  }
}

export async function transcribeVoice(audioBlob: Blob): Promise<{ transcript: string; backend: string }> {
  const formData = new FormData();
  formData.append('audio', audioBlob, 'symptom-recording.webm');
  const response = await fetch(`${API_BASE}/api/voice/transcribe`, {
    method: 'POST',
    body: formData,
  });
  if (!response.ok) {
    throw new Error(`Voice transcription failed (${response.status})`);
  }
  return response.json();
}

export function fetchLatestEvals(): Promise<EvalReport> {
  return requestJson<EvalReport>('/api/evals/latest');
}

export function runEvalsNow(): Promise<EvalReport> {
  return requestJson<EvalReport>('/api/evals/run', { method: 'POST' });
}
