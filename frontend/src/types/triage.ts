export type UrgencyLevel = 'self_care' | 'see_doctor_soon' | 'urgent_care_now';
export type LikelihoodLevel = 'likely' | 'possible' | 'less likely';
export type EvidenceStrength = 'strong' | 'moderate' | 'weak';

export interface RedFlagMatch {
  rule_id: string;
  category: string;
  description: string;
  action: string;
}

export interface RedFlagResult {
  is_emergency: boolean;
  matched_rules: RedFlagMatch[];
  message: string;
}

export interface ExtractedSymptoms {
  symptoms: string[];
  duration: string | null;
  severity: 'mild' | 'moderate' | 'severe' | 'unknown';
  body_part: string | null;
  age: number | null;
  existing_conditions: string[];
}

export interface FollowUpQuestion {
  id: string;
  question: string;
  field: string;
  input_type: 'choice' | 'text' | 'number' | 'boolean' | 'yes_no' | 'free_text';
  options: string[];
  required: boolean;
  separates_causes?: string[];
  is_red_flag?: boolean;
}

export interface PossibleExplanation {
  name: string;
  likelihood: LikelihoodLevel;
  rationale: string;
  influencing_answers?: string[];
}

export interface CitationChunk {
  source_org: string;
  title: string;
  url: string;
  snippet: string;
  score: number;
}

export interface WhyThisResult {
  symptom_factors: string[];
  followup_factors: string[];
  sources_used: string[];
  evidence_strength: EvidenceStrength;
  safety_guard_applied: boolean;
}

export interface NormalizedMapping {
  original: string;
  standardized: string;
}

export interface CheckInItem {
  id: number;
  session_id: string;
  day_label: string;
  severity_score: number;
  temperature_f: number | null;
  status_note: 'improving' | 'same' | 'worsening';
  created_at: string;
}

export interface FamilyProfile {
  id: string;
  owner_user_id?: string | null;
  label: string;
  relationship_type: 'self' | 'child' | 'parent' | 'partner' | 'other';
  age: number | null;
  existing_conditions: string[];
  allergies: string[];
  has_medical_profile?: boolean;
  created_at?: string;
}

export interface UserAccount {
  id: string;
  email: string | null;
  phone: string | null;
  full_name: string;
  role: string;
  created_at: string;
}

export interface AuthTokenResponse {
  access_token: string;
  token_type: string;
  user: UserAccount;
}

export interface OtpRequestResponse {
  challenge_id: string;
  target: string;
  provider: string;
  expires_in_seconds: number;
  dev_otp_hint?: string | null;
}

export interface MedicalProfile {
  profile_id: string;
  blood_group: string | null;
  allergies: string[];
  chronic_conditions: string[];
  current_medicines: string[];
  past_surgeries: string[];
  emergency_notes: string | null;
  medicines_notice: string;
  encrypted_at_rest: boolean;
  updated_at?: string | null;
}

export interface EmergencyContact {
  id: string;
  profile_id: string | null;
  name: string;
  relation: string;
  phone_e164: string;
  priority_order: number;
  preferred_channel: 'call' | 'sms' | 'whatsapp';
  created_at: string;
}

export interface ConsentRecord {
  id: number;
  consent_type: 'medical_data_storage' | 'emergency_contact_sharing' | 'privacy_policy';
  granted: boolean;
  policy_version: string;
  profile_id: string | null;
  granted_at: string;
}

export interface AuditLogItem {
  id: number;
  actor_user_id: string | null;
  action: string;
  resource_type: string;
  resource_id: string;
  ip_hash: string | null;
  created_at: string;
}

export interface NotifiedContactItem {
  contact_id: string;
  name: string;
  relation: string;
  channel: string;
  status: string;
  provider: string;
  detail: string;
  preview_message: string;
}

export interface NearbyHospitalItem {
  name: string;
  address: string;
  phone: string;
  distance_km: number;
  directions_url: string;
  has_emergency: boolean;
  source: string;
  is_demo: boolean;
}

export interface EmergencyTriggerResponse {
  event_id: string;
  region: string;
  primary_number: string;
  ambulance_number: string;
  contacts_notified: NotifiedContactItem[];
  hospitals: NearbyHospitalItem[];
  rate_limited: boolean;
  cooldown_seconds_remaining: number;
}

export interface AmbulanceDispatchResponse {
  dispatch_id: string;
  is_demo: boolean;
  demo_badge: string;
  eta_minutes: number;
  vehicle_label: string;
  status: string;
  status_updates: string[];
  emergency_call_number: string;
}

export interface DoctorSlotItem {
  id: string;
  slot_start: string;
  slot_end: string;
  is_booked: boolean;
}

export interface DoctorListItem {
  id: string;
  name: string;
  specialization: string;
  languages: string[];
  fee_inr: number;
  clinic_name: string;
  city: string;
  pincode: string;
  address: string;
  lat: number;
  lng: number;
  rating: number | null;
  is_demo: boolean;
  distance_km: number | null;
  available_today: boolean;
  next_available_slot: string | null;
  slots: DoctorSlotItem[];
}

export interface DoctorDirectoryResponse {
  recommended_specialties: string[];
  urgent_er_first: boolean;
  urgent_er_notice: string | null;
  er_hospitals: NearbyHospitalItem[];
  doctors: DoctorListItem[];
  nearby_clinics: NearbyHospitalItem[];
  nearby_clinics_label: string;
}

export interface AppointmentItem {
  id: string;
  doctor_id: string;
  doctor_name: string;
  doctor_specialization: string;
  clinic_name: string;
  is_demo_doctor: boolean;
  slot_id: string;
  slot_start: string;
  slot_end: string;
  patient_name: string;
  status: string;
  share_triage_summary: boolean;
  share_medical_profile: boolean;
  confirmation_channel: string;
  confirmation_detail: string;
  reminder_24h_status: string;
  reminder_2h_status: string;
  what_to_carry_checklist: string[];
  suggested_questions: string[];
  triage_summary_attached: boolean;
  medical_profile_attached: boolean;
  created_at: string;
}

export interface DoctorDashboardAppointment {
  id: string;
  slot_start: string;
  slot_end: string;
  patient_name: string;
  status: string;
  triage_summary_snapshot: Record<string, unknown> | null;
  medical_profile_snapshot: Record<string, unknown> | null;
  consent_note: string;
}

export interface DoctorAuthResponse {
  access_token: string;
  token_type: string;
  doctor: DoctorListItem;
}

export type AvatarState = 'idle' | 'listening' | 'thinking' | 'speaking';

export interface VoiceChatResponse {
  conversation_id: string;
  assistant_name: string;
  avatar_provider: string;
  language: 'hi' | 'hinglish' | 'en';
  tts_locale: string;
  intent: string;
  action: string;
  reply_text: string;
  disclaimer: string;
  is_emergency: boolean;
  red_flag: RedFlagResult | null;
  follow_up_question: FollowUpQuestion | null;
  triage_result: TriageResult | null;
  doctor_suggestion: {
    doctor_id: string;
    doctor_name: string;
    specialization: string;
    clinic_name: string;
    fee_inr: number;
    slot_id: string;
    slot_start: string;
    slot_label: string;
  } | null;
  appointment: Record<string, unknown> | null;
  checklist: string[];
  contacts: Array<{
    id: string;
    name: string;
    relation: string;
    phone_e164: string;
  }>;
  suggested_replies: string[];
}

export interface EphemeralContext {
  initial_text: string;
  extracted_symptoms: ExtractedSymptoms;
  emergency_number: string;
}

export type EvalLabel = 'mild' | 'moderate' | 'emergency';

export interface EvalClassMetrics {
  precision: number;
  recall: number;
  f1: number;
  support: number;
}

export interface EvalCaseOutcome {
  id: string;
  category: string;
  expected: EvalLabel;
  predicted: EvalLabel;
  correct: boolean;
  is_emergency: boolean;
}

export interface EvalReport {
  total_cases: number;
  correct_cases: number;
  overall_accuracy: number;
  emergency_recall: number;
  under_triaged_emergencies: number;
  safety_guard_clean: boolean;
  safety_violations_count: number;
  labels: EvalLabel[];
  per_class_metrics: Record<EvalLabel, EvalClassMetrics>;
  confusion_matrix: Record<EvalLabel, Record<EvalLabel, number>>;
  cases: EvalCaseOutcome[];
}

export interface TimelineResponse {
  session_id: string;
  trend: 'improving' | 'stable' | 'worsening' | 'insufficient_data';
  trend_alert: string | null;
  checkins: CheckInItem[];
}

export interface DoctorVisitSummary {
  session_id: string;
  generated_at: string;
  chief_symptoms: string[];
  duration: string;
  severity: string;
  body_part: string | null;
  age: number | null;
  existing_conditions: string[];
  follow_up_qa: Record<string, string>;
  urgency: UrgencyLevel;
  urgency_label: string;
  possible_explanations: PossibleExplanation[];
  general_guidance: string[];
  while_waiting_guidance?: string[];
  seek_urgent_care_if: string[];
  disclaimer: string;
}

export interface TriageResult {
  session_id: string;
  is_emergency: boolean;
  urgency: UrgencyLevel;
  urgency_label: string;
  confidence: number;
  possible_explanations: PossibleExplanation[];
  what_to_do_next: string[];
  while_waiting_guidance?: string[];
  seek_urgent_care_if: string[];
  missing_info: string[];
  what_i_still_dont_know?: string[];
  matched_protocols?: string[];
  key_factors: string[];
  citations?: CitationChunk[];
  evidence_strength?: EvidenceStrength;
  uncertain_context_note?: string | null;
  why_this_result?: WhyThisResult | null;
  normalized_mappings?: NormalizedMapping[];
  safety_guard_triggered?: boolean;
  red_flag_result: RedFlagResult | null;
  extracted_symptoms: ExtractedSymptoms | null;
  doctor_summary: DoctorVisitSummary;
  emergency_number: string;
  disclaimer: string;
}

export interface TriageStartResponse {
  session_id: string;
  status: 'emergency' | 'needs_followup' | 'completed';
  red_flag: RedFlagResult;
  extracted_symptoms: ExtractedSymptoms | null;
  normalized_mappings?: NormalizedMapping[];
  follow_up_questions: FollowUpQuestion[];
  result: TriageResult | null;
  emergency_number: string;
  disclaimer: string;
}

export interface TriageAnswerResponse {
  session_id: string;
  status: 'emergency' | 'needs_followup' | 'completed';
  red_flag: RedFlagResult | null;
  follow_up_questions: FollowUpQuestion[];
  result: TriageResult | null;
  emergency_number: string;
  disclaimer: string;
}

export interface FeedbackPayload {
  session_id: string;
  rating: number;
  helpful: boolean;
  comment?: string;
}
