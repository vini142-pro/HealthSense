import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { EmergencyScreen } from '../components/EmergencyScreen';

describe('EmergencyScreen', () => {
  it('displays red emergency alert, emergency number, and matched rules', () => {
    const onStartOver = vi.fn();
    render(
      <EmergencyScreen
        emergencyNumber="112"
        redFlag={{
          is_emergency: true,
          message: 'Potential medical emergency detected. Call 112 immediately.',
          matched_rules: [
            {
              rule_id: 'RF_CHEST_PAIN',
              category: 'cardiac',
              description: 'Chest pain or pressure',
              action: 'Call emergency services immediately.',
            },
          ],
        }}
        result={null}
        onStartOver={onStartOver}
      />,
    );

    const alert = screen.getByRole('alert');
    expect(alert).toBeInTheDocument();
    expect(screen.getByText(/Seek Immediate Emergency Medical Care/i)).toBeInTheDocument();
    expect(screen.getByText('112')).toBeInTheDocument();
    expect(screen.getByText(/Chest pain or pressure/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Start new check/i }));
    expect(onStartOver).toHaveBeenCalledTimes(1);
  });
});
