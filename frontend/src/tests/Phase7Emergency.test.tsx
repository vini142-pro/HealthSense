import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { EmergencyScreen } from '../components/EmergencyScreen';

describe('Phase 7 Emergency Mode UI', () => {
  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it('shows 10s countdown, CANCEL button, regional override (112/108 vs 911), tel link, hospitals, contacts, and Demo ambulance badge', async () => {
    vi.useFakeTimers();

    const mockHospitals = [
      {
        name: 'AIIMS Emergency & Trauma Centre',
        address: 'Ansari Nagar',
        phone: '+91-11-26588500',
        distance_km: 1.5,
        directions_url: 'https://www.google.com/maps/dir/?api=1&destination=28.57,77.21',
        has_emergency: true,
        source: 'demo_fallback',
        is_demo: true,
      },
    ];

    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/api/emergency/trigger')) {
          return {
            ok: true,
            json: async () => ({
              event_id: 'ev-123',
              region: 'IN',
              primary_number: '112',
              ambulance_number: '108',
              contacts_notified: [
                {
                  contact_id: 'c-1',
                  name: 'Meera Sharma',
                  relation: 'spouse',
                  channel: 'whatsapp',
                  status: 'sent_mock',
                  provider: 'mock',
                  detail: 'Queued',
                  preview_message: 'URGENT: Rohan may need urgent medical help.',
                },
              ],
              hospitals: mockHospitals,
              rate_limited: false,
              cooldown_seconds_remaining: 0,
            }),
          };
        }
        if (url.includes('/api/emergency/hospitals')) {
          return { ok: true, json: async () => mockHospitals };
        }
        if (url.includes('/api/emergency/ambulance')) {
          return {
            ok: true,
            json: async () => ({
              dispatch_id: 'demo-amb-1',
              is_demo: true,
              demo_badge: 'Demo – not a real dispatch',
              eta_minutes: 8,
              vehicle_label: 'ALS-IN-DEMO-108',
              status: 'en_route_simulated',
              status_updates: ['Simulated unit assigned'],
              emergency_call_number: '108',
            }),
          };
        }
        return { ok: true, json: async () => ({ cancelled: true }) };
      }),
    );

    render(
      <EmergencyScreen
        emergencyNumber="112 / 108"
        redFlag={{
          is_emergency: true,
          message: 'Chest pain or sweating detected.',
          matched_rules: [
            {
              rule_id: 'RF_CHEST_PAIN',
              category: 'cardiac',
              description: 'Seene mein tez dard / chest pain',
              action: 'Call emergency services immediately.',
            },
          ],
        }}
        result={null}
        onStartOver={vi.fn()}
      />,
    );

    // 10s countdown is visible and decrements cleanly
    expect(screen.getByTestId('emergency-countdown')).toHaveTextContent('10s');
    await act(async () => {
      vi.advanceTimersByTime(1000);
    });
    expect(screen.getByTestId('emergency-countdown')).toHaveTextContent('9s');

    // Regional tel: links for India (112 primary + 108 ambulance)
    expect(screen.getByRole('link', { name: /Tap to Call 112/i })).toHaveAttribute('href', 'tel:112');
    expect(screen.getByRole('link', { name: /Call Ambulance 108/i })).toHaveAttribute(
      'href',
      'tel:108',
    );

    // Contacts + ER hospitals rendered after trigger resolves
    expect(screen.getByText(/Meera Sharma/i)).toBeInTheDocument();
    expect(screen.getByText(/AIIMS Emergency & Trauma Centre/i)).toBeInTheDocument();

    // Simulated Ambulance clearly badged Demo – not a real dispatch
    expect(screen.getByText(/Demo – not a real dispatch/i)).toBeInTheDocument();
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /Request Ambulance \(Demo\)/i }));
    });
    expect(screen.getByText(/ALS-IN-DEMO-108/i)).toBeInTheDocument();

    // Manual override to US (911)
    await act(async () => {
      fireEvent.change(screen.getByLabelText('Emergency region override'), {
        target: { value: 'US' },
      });
    });
    expect(screen.getByRole('link', { name: /Tap to Call 911/i })).toHaveAttribute('href', 'tel:911');

    // Cancel countdown works
    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /CANCEL/i }));
    });
    expect(screen.getByText(/Auto-dial prompt cancelled/i)).toBeInTheDocument();
  });
});
