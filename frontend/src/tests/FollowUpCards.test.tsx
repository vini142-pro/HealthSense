import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { FollowUpCards } from '../components/FollowUpCards';

describe('FollowUpCards', () => {
  it('requires all questions answered before submitting', () => {
    const onSubmit = vi.fn();
    render(
      <FollowUpCards
        questions={[
          {
            id: 'temperature',
            field: 'temperature',
            question: 'Have you measured a fever?',
            input_type: 'choice',
            options: ['No fever (normal)', 'Mild fever'],
            required: true,
          },
          {
            id: 'breathing',
            field: 'breathing',
            question: 'Any trouble breathing?',
            input_type: 'choice',
            options: ['No, breathing normally', 'Yes - severe trouble breathing'],
            required: true,
          },
        ]}
        extracted={{
          symptoms: ['cough'],
          duration: '2 days',
          severity: 'mild',
          body_part: 'chest / throat',
          age: null,
          existing_conditions: [],
        }}
        loading={false}
        error={null}
        onSubmitAnswers={onSubmit}
      />,
    );

    const submitButton = screen.getByRole('button', { name: /View Triage Guidance/i });
    expect(submitButton).toBeDisabled();

    fireEvent.click(screen.getByRole('radio', { name: 'No fever (normal)' }));
    expect(submitButton).toBeDisabled();

    fireEvent.click(screen.getByRole('radio', { name: 'No, breathing normally' }));
    expect(submitButton).toBeEnabled();

    fireEvent.click(submitButton);
    expect(onSubmit).toHaveBeenCalledWith({
      temperature: 'No fever (normal)',
      breathing: 'No, breathing normally',
    });
  });

  it('supports custom Other (specify) answer input', () => {
    const onSubmit = vi.fn();
    render(
      <FollowUpCards
        questions={[
          {
            id: 'gi_location',
            field: 'gi_location',
            question: 'Where is the discomfort?',
            input_type: 'choice',
            options: ['Upper stomach', 'Lower right abdomen'],
            required: true,
          },
        ]}
        extracted={null}
        loading={false}
        error={null}
        onSubmitAnswers={onSubmit}
      />,
    );

    fireEvent.click(screen.getByRole('radio', { name: /Other \(specify\)/i }));
    const input = screen.getByLabelText(/Custom answer for Where is the discomfort\?/i);
    fireEvent.change(input, { target: { value: 'Around belly button after dinner' } });

    const submitButton = screen.getByRole('button', { name: /View Triage Guidance/i });
    expect(submitButton).toBeEnabled();
    fireEvent.click(submitButton);
    expect(onSubmit).toHaveBeenCalledWith({
      gi_location: 'Other: Around belly button after dinner',
    });
  });
});
