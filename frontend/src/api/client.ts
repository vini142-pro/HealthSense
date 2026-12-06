import type {
  AmbulanceDispatchResponse,
  AppointmentItem,
  AuditLogItem,
  AuthTokenResponse,
  ConsentRecord,
  DoctorAuthResponse,
  DoctorDashboardAppointment,
  DoctorDirectoryResponse,
  EmergencyContact,
  EmergencyTriggerResponse,
  EphemeralContext,
  EvalReport,
  FamilyProfile,
  FeedbackPayload,
  MedicalProfile,
  NearbyHospitalItem,
  OtpRequestResponse,
  TimelineResponse,
  TriageAnswerResponse,
  TriageResult,
  TriageStartResponse,
  UserAccount,
  VoiceChatResponse,
} from '../types/triage';

const API_BASE = import.meta.env.VITE_API_BASE_URL ?? '';
const TOKEN_STORAGE_KEY = 'healthsense_auth_token';
const DOCTOR_TOKEN_STORAGE_KEY = 'healthsense_doctor_token';

export function getDoctorToken(): string | null {
  try {
    return typeof localStorage !== 'undefined' ? localStorage.getItem(DOCTOR_TOKEN_STORAGE_KEY) : null;
  } catch {
    return null;
  }
}

export function setDoctorToken(token: string | null): void {
  try {
    if (typeof localStorage === 'undefined') return;
    if (token) {
      localStorage.setItem(DOCTOR_TOKEN_STORAGE_KEY, token);
    } else {
      localStorage.removeItem(DOCTOR_TOKEN_STORAGE_KEY);
    }
  } catch {
    // ignore storage errors
  }
}

export function getAuthToken(): string | null {
  try {
    return typeof localStorage !== 'undefined' ? localStorage.getItem(TOKEN_STORAGE_KEY) : null;
  } catch {
    return null;
  }
}

export function setAuthToken(token: string | null): void {
  try {
    if (typeof localStorage === 'undefined') return;
    if (token) {
      localStorage.setItem(TOKEN_STORAGE_KEY, token);
    } else {
      localStorage.removeItem(TOKEN_STORAGE_KEY);
    }
  } catch {
    // ignore storage errors
  }
}

async function requestJson<T>(path: string, init?: RequestInit): Promise<T> {
  const token = getAuthToken();
  const response = await fetch(`${API_BASE}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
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
  const token = getAuthToken();
  const response = await fetch(`${API_BASE}/api/profiles/${profileId}`, {
    method: 'DELETE',
    headers: token ? { Authorization: `Bearer ${token}` } : undefined,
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

export function registerAccount(payload: {
  email: string;
  password: string;
  full_name: string;
  phone?: string;
}): Promise<AuthTokenResponse> {
  return requestJson<AuthTokenResponse>('/api/auth/register', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function loginAccount(payload: { email: string; password: string }): Promise<AuthTokenResponse> {
  return requestJson<AuthTokenResponse>('/api/auth/login', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function requestOtp(payload: { target: string; full_name?: string }): Promise<OtpRequestResponse> {
  return requestJson<OtpRequestResponse>('/api/auth/otp/request', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function verifyOtp(payload: {
  challenge_id: string;
  target: string;
  otp_code: string;
  full_name?: string;
}): Promise<AuthTokenResponse> {
  return requestJson<AuthTokenResponse>('/api/auth/otp/verify', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function fetchCurrentUser(): Promise<UserAccount> {
  return requestJson<UserAccount>('/api/auth/me');
}

export function fetchMedicalProfile(profileId: string): Promise<MedicalProfile> {
  return requestJson<MedicalProfile>(`/api/profiles/${profileId}/medical`);
}

export function saveMedicalProfile(
  profileId: string,
  payload: {
    blood_group: string | null;
    allergies: string[];
    chronic_conditions: string[];
    current_medicines: string[];
    past_surgeries: string[];
    emergency_notes: string | null;
    consent_granted: boolean;
  },
): Promise<MedicalProfile> {
  return requestJson<MedicalProfile>(`/api/profiles/${profileId}/medical`, {
    method: 'PUT',
    body: JSON.stringify(payload),
  });
}

export function listEmergencyContacts(): Promise<EmergencyContact[]> {
  return requestJson<EmergencyContact[]>('/api/contacts');
}

export function createEmergencyContact(payload: {
  name: string;
  relation: string;
  phone_e164: string;
  priority_order: number;
  preferred_channel: 'call' | 'sms' | 'whatsapp';
  profile_id?: string | null;
}): Promise<EmergencyContact> {
  return requestJson<EmergencyContact>('/api/contacts', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function deleteEmergencyContact(contactId: string): Promise<void> {
  const token = getAuthToken();
  const response = await fetch(`${API_BASE}/api/contacts/${contactId}`, {
    method: 'DELETE',
    headers: token ? { Authorization: `Bearer ${token}` } : undefined,
  });
  if (!response.ok) {
    throw new Error(`Unable to delete emergency contact (${response.status})`);
  }
}

export function recordConsent(payload: {
  consent_type: ConsentRecord['consent_type'];
  granted: boolean;
  profile_id?: string | null;
}): Promise<ConsentRecord> {
  return requestJson<ConsentRecord>('/api/privacy/consent', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function listConsents(): Promise<ConsentRecord[]> {
  return requestJson<ConsentRecord[]>('/api/privacy/consent');
}

export function listAuditLogs(): Promise<AuditLogItem[]> {
  return requestJson<AuditLogItem[]>('/api/privacy/audit-logs');
}

export function exportMyData(): Promise<Record<string, unknown>> {
  return requestJson<Record<string, unknown>>('/api/privacy/export');
}

export async function deleteMyAccount(): Promise<void> {
  const token = getAuthToken();
  const response = await fetch(`${API_BASE}/api/privacy/account`, {
    method: 'DELETE',
    headers: token ? { Authorization: `Bearer ${token}` } : undefined,
  });
  if (!response.ok) {
    throw new Error(`Unable to delete account (${response.status})`);
  }
}

export function triggerEmergencyMode(payload: {
  session_id?: string | null;
  profile_id?: string | null;
  trigger_reason: string;
  region: string;
  lat?: number | null;
  lng?: number | null;
  notify_contacts?: boolean;
}): Promise<EmergencyTriggerResponse> {
  return requestJson<EmergencyTriggerResponse>('/api/emergency/trigger', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function cancelEmergencyMode(
  eventId: string,
): Promise<{ event_id: string; cancelled: boolean }> {
  return requestJson(`/api/emergency/${eventId}/cancel`, {
    method: 'POST',
  });
}

export function fetchNearestEmergencyHospitals(params: {
  region: string;
  lat?: number | null;
  lng?: number | null;
}): Promise<NearbyHospitalItem[]> {
  const qs = new URLSearchParams({ region: params.region });
  if (params.lat !== null && params.lat !== undefined) qs.set('lat', String(params.lat));
  if (params.lng !== null && params.lng !== undefined) qs.set('lng', String(params.lng));
  return requestJson<NearbyHospitalItem[]>(`/api/emergency/hospitals?${qs.toString()}`);
}

export function requestSimulatedAmbulance(payload: {
  event_id?: string | null;
  region: string;
  lat?: number | null;
  lng?: number | null;
}): Promise<AmbulanceDispatchResponse> {
  return requestJson<AmbulanceDispatchResponse>('/api/emergency/ambulance', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function fetchDoctorsDirectory(params: {
  specialty?: string;
  language?: string;
  city?: string;
  pincode?: string;
  lat?: number | null;
  lng?: number | null;
  max_distance_km?: number;
  max_fee?: number;
  available_today?: boolean;
  session_id?: string | null;
  urgency?: string;
  symptoms?: string;
}): Promise<DoctorDirectoryResponse> {
  const qs = new URLSearchParams();
  if (params.specialty) qs.set('specialty', params.specialty);
  if (params.language) qs.set('language', params.language);
  if (params.city) qs.set('city', params.city);
  if (params.pincode) qs.set('pincode', params.pincode);
  if (params.lat !== null && params.lat !== undefined) qs.set('lat', String(params.lat));
  if (params.lng !== null && params.lng !== undefined) qs.set('lng', String(params.lng));
  if (params.max_distance_km) qs.set('max_distance_km', String(params.max_distance_km));
  if (params.max_fee) qs.set('max_fee', String(params.max_fee));
  if (params.available_today) qs.set('available_today', 'true');
  if (params.session_id) qs.set('session_id', params.session_id);
  if (params.urgency) qs.set('urgency', params.urgency);
  if (params.symptoms) qs.set('symptoms', params.symptoms);
  return requestJson<DoctorDirectoryResponse>(`/api/doctors?${qs.toString()}`);
}

export function bookAppointment(payload: {
  doctor_id: string;
  slot_id: string;
  patient_name: string;
  patient_phone?: string;
  profile_id?: string | null;
  session_id?: string | null;
  share_triage_summary: boolean;
  share_medical_profile: boolean;
  confirmation_channel: 'sms' | 'whatsapp' | 'email';
}): Promise<AppointmentItem> {
  return requestJson<AppointmentItem>('/api/appointments', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export function listAppointments(params?: {
  session_id?: string | null;
  ids?: string[];
}): Promise<AppointmentItem[]> {
  const qs = new URLSearchParams();
  if (params?.session_id) qs.set('session_id', params.session_id);
  if (params?.ids?.length) qs.set('ids', params.ids.join(','));
  const query = qs.toString();
  return requestJson<AppointmentItem[]>(`/api/appointments${query ? `?${query}` : ''}`);
}

export function rescheduleAppointment(
  appointmentId: string,
  newSlotId: string,
): Promise<AppointmentItem> {
  return requestJson<AppointmentItem>(`/api/appointments/${appointmentId}/reschedule`, {
    method: 'PATCH',
    body: JSON.stringify({ new_slot_id: newSlotId }),
  });
}

export function cancelAppointment(appointmentId: string): Promise<AppointmentItem> {
  return requestJson<AppointmentItem>(`/api/appointments/${appointmentId}/cancel`, {
    method: 'POST',
  });
}

export function loginDoctor(payload: {
  email: string;
  password: string;
}): Promise<DoctorAuthResponse> {
  return requestJson<DoctorAuthResponse>('/api/doctors/login', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function fetchDoctorDashboardAppointments(): Promise<DoctorDashboardAppointment[]> {
  const doctorToken = getDoctorToken();
  const response = await fetch(`${API_BASE}/api/doctors/dashboard/appointments`, {
    headers: {
      'Content-Type': 'application/json',
      ...(doctorToken ? { Authorization: `Bearer ${doctorToken}` } : {}),
    },
  });
  if (!response.ok) {
    let detail = `Unable to fetch doctor appointments (${response.status})`;
    try {
      const body = await response.json();
      if (typeof body?.detail === 'string') detail = body.detail;
    } catch {
      // ignore parse failure
    }
    throw new Error(detail);
  }
  return response.json();
}

export function sendVoiceChatTurn(payload: {
  transcript: string;
  conversation_id?: string | null;
  preferred_language?: string | null;
  emergency_number?: string;
  profile_id?: string | null;
  city?: string | null;
}): Promise<VoiceChatResponse> {
  return requestJson<VoiceChatResponse>('/api/voice/chat', {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}
