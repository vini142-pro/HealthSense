import { render, screen } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { ResultView } from '../components/ResultView';
import type { TriageResult } from '../types/triage';

const baseResult: TriageResult = {
  session_id: '12345678-abcd-efgh',
  is_emergency: false,
  urgency: 'self_care',
  urgency_label: 'Self-care',
  confidence: 0.72,
  possible_explanations: [
    {
      name: 'Upper respiratory viral illness',
      likelihood: 'likely',
      rationale: 'Common cold symptoms often reflect a mild viral upper airway infection.',
    },
  ],
  what_to_do_next: ['Rest and hydrate with water.'],
  while_waiting_guidance: ['Gargle gently with warm salt water and sip warm fluids.'],
  seek_urgent_care_if: ['Call 112 if breathing becomes difficult.'],
  missing_info: ['Exact age'],
  key_factors: ['Mild symptoms with no red-flag warning signs'],
  citations: [
    {
      source_org: 'NHS',
      title: 'Common Cold Guidance',
      url: 'https://www.nhs.uk/conditions/common-cold/',
      snippet: 'Rest and drink plenty of fluids.',
      score: 0.78,
    },
  ],
  evidence_strength: 'strong',
  uncertain_context_note: null,
  why_this_result: {
    symptom_factors: ['sore throat', 'cough'],
    followup_factors: ['Breathing: No, breathing normally'],
    sources_used: ['NHS: Common Cold Guidance'],
    evidence_strength: 'strong',
    safety_guard_applied: false,
  },
  safety_guard_triggered: false,
  red_flag_result: null,
  extracted_symptoms: null,
  doctor_summary: {
    session_id: '12345678-abcd-efgh',
    generated_at: '2026-12-03T12:00:00Z',
    chief_symptoms: ['sore throat', 'cough'],
    duration: '2 days',
    severity: 'mild',
    body_part: 'throat',
    age: 30,
    existing_conditions: [],
    follow_up_qa: { breathing: 'No, breathing normally' },
    urgency: 'self_care',
    urgency_label: 'Self-care',
    possible_explanations: [],
    general_guidance: ['Rest and hydrate with water.'],
    seek_urgent_care_if: ['Call 112 if breathing becomes difficult.'],
    disclaimer: 'This is not a medical diagnosis.',
  },
  emergency_number: '112 / 911',
  disclaimer: 'This is not a medical diagnosis.',
};

describe('ResultView Phase 2 features', () => {
  it('renders Why This Result panel, trusted citations, and Download PDF button', () => {
    render(<ResultView result={baseResult} onStartOver={vi.fn()} />);

    expect(screen.getByText('Why this result?')).toBeInTheDocument();
    expect(screen.getByText(/Evidence: strong/i)).toBeInTheDocument();
    expect(screen.getByText('Trusted Health References')).toBeInTheDocument();
    expect(screen.getByText('Common Cold Guidance')).toBeInTheDocument();
    expect(screen.getByText(/While Waiting for Your Consultation/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Download PDF/i })).toBeInTheDocument();
  });

  it('displays weak evidence notice when uncertain_context_note is present', () => {
    render(
      <ResultView
        result={{
          ...baseResult,
          evidence_strength: 'weak',
          uncertain_context_note: "I'm not sure — insufficient matching reference context.",
        }}
        onStartOver={vi.fn()}
      />,
    );

    expect(screen.getByText('Limited Evidence Notice')).toBeInTheDocument();
    expect(screen.getByText(/I'm not sure/i)).toBeInTheDocument();
  });
});
