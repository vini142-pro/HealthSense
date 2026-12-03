import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { TimelineTracker } from '../components/TimelineTracker';

describe('TimelineTracker', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('loads timeline and logs a check-in with trend chart', async () => {
    const fetchMock = vi
      .spyOn(globalThis, 'fetch')
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          session_id: 'sess-1',
          trend: 'insufficient_data',
          trend_alert: null,
          checkins: [],
        }),
      } as Response)
      .mockResolvedValueOnce({
        ok: true,
        json: async () => ({
          session_id: 'sess-1',
          trend: 'worsening',
          trend_alert: 'Symptoms appear to be worsening over time.',
          checkins: [
            {
              id: 1,
              session_id: 'sess-1',
              day_label: 'Day 1',
              severity_score: 3,
              temperature_f: 99.0,
              status_note: 'same',
              created_at: '2026-12-03T10:00:00Z',
            },
            {
              id: 2,
              session_id: 'sess-1',
              day_label: 'Day 2',
              severity_score: 7,
              temperature_f: 101.5,
              status_note: 'worsening',
              created_at: '2026-12-03T12:00:00Z',
            },
          ],
        }),
      } as Response);

    render(<TimelineTracker sessionId="sess-1" />);

    await waitFor(() => expect(fetchMock).toHaveBeenCalledTimes(1));

    fireEvent.click(screen.getByRole('button', { name: /Log check-in/i }));

    await waitFor(() =>
      expect(screen.getByText(/Symptoms appear to be worsening over time/i)).toBeInTheDocument(),
    );
    expect(screen.getByRole('img', { name: /Symptom severity trend chart/i })).toBeInTheDocument();
  });
});
