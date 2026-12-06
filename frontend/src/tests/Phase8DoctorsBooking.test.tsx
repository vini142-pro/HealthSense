import { act, fireEvent, render, screen } from '@testing-library/react';
import { afterEach, describe, expect, it, vi } from 'vitest';
import { DoctorDirectoryModal } from '../components/DoctorDirectoryModal';

describe('Phase 8 Doctors Directory & Appointment Booking UI', () => {
  afterEach(() => {
    vi.restoreAllMocks();
  });

  it('shows urgent ER-first notice, DEMO doctor badges, non-bookable clinics, and books slot with checklist', async () => {
    const slotTime = new Date(Date.now() + 3 * 3600 * 1000).toISOString();

    vi.stubGlobal(
      'fetch',
      vi.fn().mockImplementation(async (input: RequestInfo | URL) => {
        const url = String(input);
        if (url.includes('/api/doctors')) {
          return {
            ok: true,
            json: async () => ({
              recommended_specialties: ['Cardiologist', 'General Physician'],
              urgent_er_first: true,
              urgent_er_notice:
                'Urgent symptoms detected — visit the nearest Hospital / Emergency Room first.',
              er_hospitals: [
                {
                  name: 'AIIMS Emergency & Trauma Centre',
                  address: 'Ansari Nagar',
                  phone: '112',
                  distance_km: 1.4,
                  directions_url: 'https://maps.google.com',
                  has_emergency: true,
                  source: 'demo_fallback',
                  is_demo: true,
                },
              ],
              doctors: [
                {
                  id: 'demo-doc-01',
                  name: 'Dr. Ananya Sharma [DEMO]',
                  specialization: 'General Physician',
                  languages: ['English', 'Hindi'],
                  fee_inr: 500,
                  clinic_name: 'Arogya Care Clinic (Demo)',
                  city: 'Delhi',
                  pincode: '110001',
                  address: 'Connaught Place',
                  lat: 28.63,
                  lng: 77.21,
                  rating: 4.8,
                  is_demo: true,
                  distance_km: 2.1,
                  available_today: true,
                  next_available_slot: slotTime,
                  slots: [
                    {
                      id: 'demo-doc-01-slot-1',
                      slot_start: slotTime,
                      slot_end: slotTime,
                      is_booked: false,
                    },
                  ],
                },
              ],
              nearby_clinics: [
                {
                  name: 'City Health Centre',
                  address: 'Ring Road',
                  phone: '108',
                  distance_km: 3.0,
                  directions_url: 'https://maps.google.com',
                  has_emergency: true,
                  source: 'demo_fallback',
                  is_demo: true,
                },
              ],
              nearby_clinics_label: 'Nearby clinics (not bookable)',
            }),
          };
        }
        if (url.includes('/api/appointments') && url.endsWith('/api/appointments')) {
          return {
            ok: true,
            json: async () => ({
              id: 'appt-1',
              doctor_id: 'demo-doc-01',
              doctor_name: 'Dr. Ananya Sharma [DEMO]',
              doctor_specialization: 'General Physician',
              clinic_name: 'Arogya Care Clinic (Demo)',
              is_demo_doctor: true,
              slot_id: 'demo-doc-01-slot-1',
              slot_start: slotTime,
              slot_end: slotTime,
              patient_name: 'Asha Verma',
              status: 'confirmed',
              share_triage_summary: true,
              share_medical_profile: false,
              confirmation_channel: 'sms',
              confirmation_detail: 'Mock SMS confirmation queued cleanly.',
              reminder_24h_status: 'immediate (<24h to visit)',
              reminder_2h_status: 'scheduled (2 hours before)',
              what_to_carry_checklist: ['Government-issued photo ID', 'Previous lab reports'],
              suggested_questions: ['What tests would confirm what is going on?'],
              triage_summary_attached: true,
              medical_profile_attached: false,
              created_at: slotTime,
            }),
          };
        }
        return { ok: true, json: async () => [] };
      }),
    );

    await act(async () => {
      render(
        <DoctorDirectoryModal
          currentUser={null}
          selectedProfile={null}
          triageResult={null}
          sessionId="sess-1"
          onClose={vi.fn()}
        />,
      );
    });

    expect(screen.getByText(/Urgent symptoms detected/i)).toBeInTheDocument();
    expect(screen.getByText('Dr. Ananya Sharma [DEMO]')).toBeInTheDocument();
    expect(screen.getByText('DEMO')).toBeInTheDocument();
    expect(screen.getByText('Nearby clinics (not bookable)')).toBeInTheDocument();

    // Open booking drawer and confirm
    fireEvent.click(screen.getByRole('button', { name: /Book \(1 slots\)/i }));
    fireEvent.change(screen.getByPlaceholderText('Patient full name'), {
      target: { value: 'Asha Verma' },
    });

    await act(async () => {
      fireEvent.click(screen.getByRole('button', { name: /Confirm Appointment/i }));
    });

    expect(screen.getByText('What to Carry')).toBeInTheDocument();
    expect(screen.getByText('Government-issued photo ID')).toBeInTheDocument();
    expect(screen.getByText(/What tests would confirm what is going on/i)).toBeInTheDocument();
  });
});
