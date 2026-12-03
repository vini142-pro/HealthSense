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
  input_type: 'choice' | 'text' | 'number' | 'boolean';
  options: string[];
  required: boolean;
}

export interface PossibleExplanation {
  name: string;
  likelihood: LikelihoodLevel;
  rationale: string;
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
  label: string;
  relationship_type: 'self' | 'child' | 'parent' | 'partner' | 'other';
  age: number | null;
  existing_conditions: string[];
  allergies: string[];
  created_at?: string;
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
