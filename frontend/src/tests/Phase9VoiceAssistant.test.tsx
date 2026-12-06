import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { VoiceAssistantModal } from '../components/VoiceAssistantModal';

describe('Phase 9 Sehat Saathi Voice Assistant UI', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('shows NOT a doctor badge, 2D SVG AvatarProvider, elder controls, and triggers emergency on red-flag voice reply', async () => {
    const onEmergency = vi.fn();

    vi.stubGlobal(
      'fetch',
      vi.fn()
        .mockResolvedValueOnce({
          ok: true,
          json: async () => ({
            conversation_id: 'conv-1',
            assistant_name: 'Sehat Saathi',
            avatar_provider: 'svg_2d',
            language: 'hinglish',
            tts_locale: 'en-IN',
            intent: 'describe_symptoms',
            action: 'ask_followup',
            reply_text: 'Main Sehat Saathi hoon. Aapko bukhaar kitne din se hai?',
            disclaimer: 'I am Sehat Saathi, an AI health assistant, NOT a doctor.',
            is_emergency: false,
            red_flag: null,
            follow_up_question: null,
            triage_result: null,
            doctor_suggestion: null,
            appointment: null,
            checklist: [],
            contacts: [],
            suggested_replies: ['2 din se'],
          }),
        })
        .mockResolvedValueOnce({
          ok: true,
          json: async () => ({
            conversation_id: 'conv-1',
            assistant_name: 'Sehat Saathi',
            avatar_provider: 'svg_2d',
            language: 'hinglish',
            tts_locale: 'en-IN',
            intent: 'emergency',
            action: 'trigger_emergency',
            reply_text: 'Turant 112 par call karein.',
            disclaimer: 'I am Sehat Saathi, an AI health assistant, NOT a doctor.',
            is_emergency: true,
            red_flag: {
              is_emergency: true,
              matched_rules: [
                {
                  rule_id: 'RF_CHEST_PAIN',
                  category: 'cardiac',
                  description: 'Chest pain',
                  action: 'Call 112',
                },
              ],
              message: 'Emergency detected.',
            },
            follow_up_question: null,
            triage_result: null,
            doctor_suggestion: null,
            appointment: null,
            checklist: [],
            contacts: [],
            suggested_replies: [],
          }),
        }),
    );

    render(
      <VoiceAssistantModal
        emergencyNumber="112"
        selectedProfile={null}
        onEmergencyTriggered={onEmergency}
        onClose={vi.fn()}
      />,
    );

    expect(screen.getByText(/AI Health Assistant — NOT a Doctor/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Tap to Speak/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Repeat That/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Speak Slowly: ON/i })).toBeInTheDocument();
    expect(document.querySelector('[data-avatar-provider="svg_2d"]')).toBeInTheDocument();

    const input = screen.getByLabelText(/Or type your message for Sehat Saathi/i);
    fireEvent.change(input, { target: { value: 'Kal se bukhaar hai' } });
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /Send voice message/i }));
    });
    expect(screen.getByText(/Aapko bukhaar kitne din se hai/i)).toBeInTheDocument();

    // Emergency handoff triggers callback
    fireEvent.change(input, { target: { value: 'Seene mein tez dard' } });
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /Send voice message/i }));
    });
    expect(onEmergency).toHaveBeenCalledTimes(1);
  });
});
