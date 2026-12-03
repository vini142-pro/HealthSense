import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import App from '../App';
import { ResultView } from '../components/ResultView';
import { checkOfflineRedFlags } from '../data/offlineRedFlags';

describe('Offline-Lite Red-Flag Checker', () => {
  it('detects English and Hinglish emergencies while respecting negations', () => {
    const emergency = checkOfflineRedFlags('Father has seene mein dard', '112');
    expect(emergency.is_emergency).toBe(true);
    expect(emergency.matched_rules[0].rule_id).toBe('RF_CHEST_PAIN');

    const safe = checkOfflineRedFlags('Mild cough, no chest pain', '112');
    expect(safe.is_emergency).toBe(false);
  });
});

describe('Privacy Mode & Phase 4 Result UI', () => {
  it('toggles Privacy Mode in App header', () => {
    render(<App />);
    const privacyBtn = screen.getByRole('button', { name: /Toggle Privacy Mode/i });
    fireEvent.click(privacyBtn);
    expect(privacyBtn).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByText(/Privacy Mode active/i)).toBeInTheDocument();
  });

  it('shows Nearby Care Finder, Share QR button, and disables storage notice in Privacy Mode', () => {
    render(
      <ResultView
        privacyMode
        onStartOver={vi.fn()}
        result={{
          session_id: 'priv-12345678',
          is_emergency: false,
          urgency: 'see_doctor_soon',
          urgency_label: 'See a doctor soon',
          confidence: 0.76,
          possible_explanations: [
            { name: 'Viral upper respiratory illness', likelihood: 'likely', rationale: 'Common pattern.' },
          ],
          what_to_do_next: ['Rest and hydrate.'],
          seek_urgent_care_if: ['Seek urgent care if breathing worsens.'],
          missing_info: [],
          key_factors: ['Moderate fever'],
          red_flag_result: null,
          extracted_symptoms: null,
          doctor_summary: {
            session_id: 'priv-12345678',
            generated_at: '2026-12-03T12:00:00Z',
            chief_symptoms: ['fever'],
            duration: '2 days',
            severity: 'moderate',
            body_part: null,
            age: 30,
            existing_conditions: [],
            follow_up_qa: {},
            urgency: 'see_doctor_soon',
            urgency_label: 'See a doctor soon',
            possible_explanations: [],
            general_guidance: ['Rest and hydrate.'],
            seek_urgent_care_if: ['Seek urgent care if breathing worsens.'],
            disclaimer: 'This is not a medical diagnosis.',
          },
          emergency_number: '112 / 911',
          disclaimer: 'This is not a medical diagnosis.',
        }}
      />,
    );

    expect(screen.getByText('Nearby Care Finder')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Share QR/i })).toBeInTheDocument();
    expect(screen.getByText(/Privacy Mode is active/i)).toBeInTheDocument();
  });
});
