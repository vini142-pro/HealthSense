import { fireEvent, render, screen } from '@testing-library/react';
import { describe, expect, it, vi } from 'vitest';
import { AuthModal } from '../components/AuthModal';
import { PrivacyCenterModal } from '../components/PrivacyCenterModal';
import { SymptomChatInput } from '../components/SymptomChatInput';

describe('Phase 6 Accounts, Medical Pre-fill & DPDP Privacy UI', () => {
  it('renders AuthModal with Sign In, Create Account, Phone / OTP, and Guest zero-storage option', () => {
    const onGuest = vi.fn();
    render(
      <AuthModal
        onAuthenticated={vi.fn()}
        onContinueAsGuest={onGuest}
        onClose={vi.fn()}
      />,
    );

    expect(screen.getByText('HealthSense Account')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Create Account' })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Phone / OTP' })).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Continue as Guest/i }));
    expect(onGuest).toHaveBeenCalledTimes(1);
  });

  it('pre-fills saved profile age and encrypted chronic conditions and lets user confirm or edit', () => {
    const onSubmit = vi.fn();
    render(
      <SymptomChatInput
        emergencyNumber="112"
        selectedProfile={{
          id: 'prof-1',
          label: 'Mother (Senior)',
          relationship_type: 'parent',
          age: 68,
          existing_conditions: [],
          allergies: [],
        }}
        selectedMedicalProfile={{
          profile_id: 'prof-1',
          blood_group: 'O+',
          allergies: ['Penicillin'],
          chronic_conditions: ['diabetes', 'hypertension'],
          current_medicines: ['Metformin 500mg'],
          past_surgeries: [],
          emergency_notes: null,
          medicines_notice:
            'Current medicines are stored for clinician and emergency reference only. HealthSense never recommends medicines or dosages.',
          encrypted_at_rest: true,
        }}
        loading={false}
        error={null}
        onSubmit={onSubmit}
      />,
    );

    expect(screen.getByText(/Mother \(Senior\)/i)).toBeInTheDocument();
    expect(screen.getByText(/diabetes, hypertension/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Confirm \/ Edit/i }));
    const ageInput = screen.getByLabelText('Confirmed age');
    fireEvent.change(ageInput, { target: { value: '69' } });

    const textarea = screen.getByLabelText('Describe your symptoms');
    fireEvent.change(textarea, { target: { value: 'Mild fever since morning' } });

    fireEvent.click(screen.getByRole('button', { name: /Continue/i }));
    expect(onSubmit).toHaveBeenCalledWith('Mild fever since morning', null, {
      age: 69,
      conditions: ['diabetes', 'hypertension'],
    });
  });

  it('displays DPDP Privacy Policy and Data Rights controls', () => {
    render(
      <PrivacyCenterModal
        currentUser={{
          id: 'user-1',
          email: 'asha@example.com',
          phone: '+919876543210',
          full_name: 'Asha Verma',
          role: 'patient',
          created_at: '2026-12-06T00:00:00Z',
        }}
        onAccountDeleted={vi.fn()}
        onClose={vi.fn()}
      />,
    );

    expect(screen.getByText(/Digital Personal Data Protection \(DPDP Act, India\)/i)).toBeInTheDocument();
    expect(screen.getByText(/Reference-Only Medication Storage/i)).toBeInTheDocument();

    fireEvent.click(screen.getByRole('button', { name: /Consent & Data Rights/i }));
    expect(screen.getByRole('button', { name: /Export My Data/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /Delete My Account & Data/i })).toBeInTheDocument();
  });
});
