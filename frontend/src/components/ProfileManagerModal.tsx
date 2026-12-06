import { useEffect, useState, type FormEvent } from 'react';
import {
  FileHeart,
  Lock,
  Phone,
  Plus,
  Trash2,
  UserPlus,
  Users,
  X,
} from 'lucide-react';
import {
  createEmergencyContact,
  deleteEmergencyContact,
  fetchMedicalProfile,
  listEmergencyContacts,
  saveMedicalProfile,
} from '../api/client';
import type { EmergencyContact, FamilyProfile, MedicalProfile, UserAccount } from '../types/triage';

interface ProfileManagerModalProps {
  currentUser: UserAccount | null;
  profiles: FamilyProfile[];
  selectedProfileId: string | null;
  privacyMode: boolean;
  onSelectProfile: (profile: FamilyProfile | null, medical?: MedicalProfile | null) => void;
  onMedicalUpdated?: (medical: MedicalProfile) => void;
  onCreateProfile: (payload: {
    label: string;
    relationship_type: FamilyProfile['relationship_type'];
    age: number | null;
    existing_conditions: string[];
    allergies: string[];
  }) => Promise<void>;
  onDeleteProfile: (profileId: string) => Promise<void>;
  onOpenAuth: () => void;
  onClose: () => void;
}

type ModalTab = 'profiles' | 'medical' | 'contacts';

export function ProfileManagerModal({
  currentUser,
  profiles,
  selectedProfileId,
  privacyMode,
  onSelectProfile,
  onMedicalUpdated,
  onCreateProfile,
  onDeleteProfile,
  onOpenAuth,
  onClose,
}: ProfileManagerModalProps) {
  const [tab, setTab] = useState<ModalTab>('profiles');
  const [label, setLabel] = useState('');
  const [relationship, setRelationship] = useState<FamilyProfile['relationship_type']>('self');
  const [age, setAge] = useState('');
  const [conditions, setConditions] = useState('');
  const [saving, setSaving] = useState(false);

  // Encrypted medical profile state
  const [activeMedicalProfileId, setActiveMedicalProfileId] = useState<string>(
    selectedProfileId ?? profiles[0]?.id ?? '',
  );
  const [bloodGroup, setBloodGroup] = useState('');
  const [allergiesText, setAllergiesText] = useState('');
  const [chronicText, setChronicText] = useState('');
  const [medicinesText, setMedicinesText] = useState('');
  const [surgeriesText, setSurgeriesText] = useState('');
  const [emergencyNotes, setEmergencyNotes] = useState('');
  const [medicalConsent, setMedicalConsent] = useState(false);
  const [medicalMsg, setMedicalMsg] = useState<string | null>(null);
  const [medicalErr, setMedicalErr] = useState<string | null>(null);

  // Emergency contacts state
  const [contacts, setContacts] = useState<EmergencyContact[]>([]);
  const [contactName, setContactName] = useState('');
  const [contactRelation, setContactRelation] = useState('family');
  const [contactPhone, setContactPhone] = useState('');
  const [contactPriority, setContactPriority] = useState('1');
  const [contactChannel, setContactChannel] = useState<'call' | 'sms' | 'whatsapp'>('sms');
  const [contactErr, setContactErr] = useState<string | null>(null);

  useEffect(() => {
    if (!activeMedicalProfileId && profiles.length > 0) {
      setActiveMedicalProfileId(selectedProfileId ?? profiles[0].id);
    }
  }, [profiles, selectedProfileId, activeMedicalProfileId]);

  useEffect(() => {
    if (!currentUser || !activeMedicalProfileId || tab !== 'medical') return;
    setMedicalErr(null);
    fetchMedicalProfile(activeMedicalProfileId)
      .then((med) => {
        setBloodGroup(med.blood_group ?? '');
        setAllergiesText(med.allergies.join(', '));
        setChronicText(med.chronic_conditions.join(', '));
        setMedicinesText(med.current_medicines.join(', '));
        setSurgeriesText(med.past_surgeries.join(', '));
        setEmergencyNotes(med.emergency_notes ?? '');
      })
      .catch((err) => setMedicalErr(err instanceof Error ? err.message : 'Unable to load medical record'));
  }, [currentUser, activeMedicalProfileId, tab]);

  useEffect(() => {
    if (!currentUser || tab !== 'contacts') return;
    listEmergencyContacts()
      .then(setContacts)
      .catch((err) => setContactErr(err instanceof Error ? err.message : 'Unable to load contacts'));
  }, [currentUser, tab]);

  const handleCreate = async (e: FormEvent) => {
    e.preventDefault();
    if (!label.trim()) return;
    setSaving(true);
    try {
      await onCreateProfile({
        label: label.trim(),
        relationship_type: relationship,
        age: age ? Number(age) : null,
        existing_conditions: conditions
          .split(',')
          .map((c) => c.trim())
          .filter(Boolean),
        allergies: [],
      });
      setLabel('');
      setAge('');
      setConditions('');
    } finally {
      setSaving(false);
    }
  };

  const splitCsv = (raw: string) =>
    raw
      .split(',')
      .map((s) => s.trim())
      .filter(Boolean);

  const handleSaveMedical = async (e: FormEvent) => {
    e.preventDefault();
    if (!activeMedicalProfileId) return;
    setSaving(true);
    setMedicalMsg(null);
    setMedicalErr(null);
    try {
      const saved = await saveMedicalProfile(activeMedicalProfileId, {
        blood_group: bloodGroup.trim() || null,
        allergies: splitCsv(allergiesText),
        chronic_conditions: splitCsv(chronicText),
        current_medicines: splitCsv(medicinesText),
        past_surgeries: splitCsv(surgeriesText),
        emergency_notes: emergencyNotes.trim() || null,
        consent_granted: medicalConsent,
      });
      setMedicalMsg('Encrypted medical profile saved cleanly.');
      if (activeMedicalProfileId === selectedProfileId && onMedicalUpdated) {
        onMedicalUpdated(saved);
      }
    } catch (err) {
      setMedicalErr(err instanceof Error ? err.message : 'Unable to save medical profile');
    } finally {
      setSaving(false);
    }
  };

  const handleAddContact = async (e: FormEvent) => {
    e.preventDefault();
    setSaving(true);
    setContactErr(null);
    try {
      const created = await createEmergencyContact({
        name: contactName.trim(),
        relation: contactRelation.trim(),
        phone_e164: contactPhone.trim(),
        priority_order: Number(contactPriority) || 1,
        preferred_channel: contactChannel,
        profile_id: selectedProfileId,
      });
      setContacts((prev) =>
        [...prev, created].sort((a, b) => a.priority_order - b.priority_order),
      );
      setContactName('');
      setContactPhone('');
    } catch (err) {
      setContactErr(err instanceof Error ? err.message : 'Unable to save emergency contact');
    } finally {
      setSaving(false);
    }
  };

  const handleRemoveContact = async (contactId: string) => {
    await deleteEmergencyContact(contactId);
    setContacts((prev) => prev.filter((c) => c.id !== contactId));
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Family profiles, medical records, and emergency contacts"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4"
    >
      <div className="w-full max-w-xl max-h-[88vh] overflow-y-auto rounded-2xl border border-slate-200 bg-white p-6 shadow-xl dark:border-slate-800 dark:bg-slate-900 space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 font-bold text-slate-900 dark:text-white">
            <Users className="h-5 w-5 text-teal-600" aria-hidden="true" />
            <span>Caregiver Profiles & Safety Circle</span>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close family profiles"
            className="rounded-lg p-1 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="grid grid-cols-3 gap-1.5 rounded-xl bg-slate-100 p-1 text-xs font-medium dark:bg-slate-800">
          <button
            type="button"
            onClick={() => setTab('profiles')}
            className={`inline-flex items-center justify-center gap-1 rounded-lg py-1.5 ${
              tab === 'profiles'
                ? 'bg-white text-slate-900 shadow-sm dark:bg-slate-900 dark:text-white'
                : 'text-slate-600 dark:text-slate-300'
            }`}
          >
            <Users className="h-3.5 w-3.5" aria-hidden="true" />
            Family
          </button>
          <button
            type="button"
            onClick={() => setTab('medical')}
            className={`inline-flex items-center justify-center gap-1 rounded-lg py-1.5 ${
              tab === 'medical'
                ? 'bg-white text-slate-900 shadow-sm dark:bg-slate-900 dark:text-white'
                : 'text-slate-600 dark:text-slate-300'
            }`}
          >
            <FileHeart className="h-3.5 w-3.5" aria-hidden="true" />
            Medical Profile
          </button>
          <button
            type="button"
            onClick={() => setTab('contacts')}
            className={`inline-flex items-center justify-center gap-1 rounded-lg py-1.5 ${
              tab === 'contacts'
                ? 'bg-white text-slate-900 shadow-sm dark:bg-slate-900 dark:text-white'
                : 'text-slate-600 dark:text-slate-300'
            }`}
          >
            <Phone className="h-3.5 w-3.5" aria-hidden="true" />
            Emergency Contacts
          </button>
        </div>

        {privacyMode && (
          <div className="rounded-xl bg-amber-50 px-3 py-2 text-xs text-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
            Privacy Mode is active — profiles created now stay only in browser memory and are not
            persisted to the database.
          </div>
        )}

        {tab === 'profiles' && (
          <>
            <div className="space-y-2 max-h-48 overflow-y-auto">
              <button
                type="button"
                onClick={() => onSelectProfile(null, null)}
                className={`w-full rounded-xl border px-3.5 py-2.5 text-left text-xs transition ${
                  selectedProfileId === null
                    ? 'border-teal-600 bg-teal-50 dark:bg-teal-950/40'
                    : 'border-slate-200 dark:border-slate-700'
                }`}
              >
                <div className="font-semibold">Guest / No Profile Selected</div>
                <div className="text-slate-500 dark:text-slate-400">
                  Stores nothing unless you sign in and select a profile
                </div>
              </button>

              {profiles.map((profile) => (
                <div
                  key={profile.id}
                  className={`flex items-center justify-between rounded-xl border px-3.5 py-2.5 text-xs ${
                    selectedProfileId === profile.id
                      ? 'border-teal-600 bg-teal-50 dark:bg-teal-950/40'
                      : 'border-slate-200 dark:border-slate-700'
                  }`}
                >
                  <button
                    type="button"
                    onClick={async () => {
                      let loadedMed: MedicalProfile | null = null;
                      if (currentUser && !profile.id.startsWith('local-')) {
                        loadedMed = await fetchMedicalProfile(profile.id).catch(() => null);
                      }
                      onSelectProfile(profile, loadedMed);
                    }}
                    className="flex-1 text-left"
                  >
                    <div className="flex items-center gap-1.5 font-semibold text-slate-900 dark:text-white">
                      <span>
                        {profile.label} ({profile.relationship_type})
                      </span>
                      {profile.has_medical_profile && (
                        <span className="inline-flex items-center gap-0.5 rounded bg-emerald-100 px-1.5 py-0.5 text-[10px] font-medium text-emerald-800 dark:bg-emerald-950/50 dark:text-emerald-200">
                          <Lock className="h-2.5 w-2.5" aria-hidden="true" />
                          Encrypted Record
                        </span>
                      )}
                    </div>
                    <div className="text-slate-500 dark:text-slate-400">
                      {profile.age !== null ? `Age ${profile.age}` : 'Age unspecified'} •{' '}
                      {profile.existing_conditions.length > 0
                        ? profile.existing_conditions.join(', ')
                        : 'Select to review or edit conditions'}
                    </div>
                  </button>
                  <button
                    type="button"
                    aria-label={`Delete ${profile.label}`}
                    onClick={() => onDeleteProfile(profile.id)}
                    className="ml-2 rounded-lg p-1.5 text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/40"
                  >
                    <Trash2 className="h-3.5 w-3.5" />
                  </button>
                </div>
              ))}
            </div>

            <form
              onSubmit={handleCreate}
              className="border-t border-slate-200 pt-4 dark:border-slate-800 space-y-3 text-xs"
            >
              <div className="font-semibold text-slate-800 dark:text-slate-200">
                Add Family Profile (Caregiver Friendly)
              </div>
              <div className="grid grid-cols-3 gap-2">
                <input
                  type="text"
                  placeholder="Name / Label"
                  value={label}
                  onChange={(e) => setLabel(e.target.value)}
                  className="rounded-lg border border-slate-300 bg-slate-50 px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
                <select
                  value={relationship}
                  onChange={(e) => setRelationship(e.target.value as FamilyProfile['relationship_type'])}
                  className="rounded-lg border border-slate-300 bg-slate-50 px-2 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                >
                  <option value="self">Self</option>
                  <option value="parent">Parent</option>
                  <option value="child">Child</option>
                  <option value="partner">Partner</option>
                  <option value="other">Other</option>
                </select>
                <input
                  type="number"
                  min="0"
                  max="120"
                  placeholder="Age"
                  value={age}
                  onChange={(e) => setAge(e.target.value)}
                  className="rounded-lg border border-slate-300 bg-slate-50 px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
              </div>
              <div className="flex gap-2">
                <input
                  type="text"
                  placeholder="Existing conditions (comma-separated, e.g. asthma, diabetes)"
                  value={conditions}
                  onChange={(e) => setConditions(e.target.value)}
                  className="flex-1 rounded-lg border border-slate-300 bg-slate-50 px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
                <button
                  type="submit"
                  disabled={saving || !label.trim()}
                  className="inline-flex items-center gap-1 rounded-lg bg-teal-600 px-3 py-1.5 font-semibold text-white hover:bg-teal-700 disabled:opacity-50"
                >
                  <UserPlus className="h-3.5 w-3.5" aria-hidden="true" />
                  Add
                </button>
              </div>
            </form>
          </>
        )}

        {tab === 'medical' && (
          <div className="space-y-3 text-xs">
            {!currentUser ? (
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-center space-y-2 dark:border-slate-700 dark:bg-slate-800">
                <p className="text-slate-700 dark:text-slate-200">
                  Sign in to encrypt and store blood group, allergies, chronic conditions, and
                  reference medicines under DPDP consent protection.
                </p>
                <button
                  type="button"
                  onClick={onOpenAuth}
                  className="rounded-xl bg-teal-600 px-4 py-2 font-semibold text-white hover:bg-teal-700"
                >
                  Sign In / Create Account
                </button>
              </div>
            ) : profiles.length === 0 ? (
              <p className="text-slate-500">Create a family profile first in the Family tab.</p>
            ) : (
              <form onSubmit={handleSaveMedical} className="space-y-3">
                <div className="flex items-center justify-between gap-2">
                  <label className="font-semibold text-slate-700 dark:text-slate-200">
                    Editing Profile:
                  </label>
                  <select
                    aria-label="Select family profile for medical record"
                    value={activeMedicalProfileId}
                    onChange={(e) => setActiveMedicalProfileId(e.target.value)}
                    className="rounded-lg border border-slate-300 bg-slate-50 px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                  >
                    {profiles.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.label} ({p.relationship_type})
                      </option>
                    ))}
                  </select>
                </div>

                <div className="grid grid-cols-2 gap-2">
                  <input
                    type="text"
                    placeholder="Blood Group (e.g. O+, B-)"
                    value={bloodGroup}
                    onChange={(e) => setBloodGroup(e.target.value)}
                    className="rounded-lg border border-slate-300 bg-slate-50 px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                  />
                  <input
                    type="text"
                    placeholder="Allergies (comma-separated)"
                    value={allergiesText}
                    onChange={(e) => setAllergiesText(e.target.value)}
                    className="rounded-lg border border-slate-300 bg-slate-50 px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                  />
                </div>
                <input
                  type="text"
                  placeholder="Chronic conditions (comma-separated, e.g. hypertension, asthma)"
                  value={chronicText}
                  onChange={(e) => setChronicText(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-slate-50 px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
                <div>
                  <input
                    type="text"
                    placeholder="Current medicines (plain text list for doctor/emergency only)"
                    value={medicinesText}
                    onChange={(e) => setMedicinesText(e.target.value)}
                    className="w-full rounded-lg border border-slate-300 bg-slate-50 px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                  />
                  <p className="mt-1 text-[11px] text-slate-500 dark:text-slate-400">
                    Stored for clinician & emergency reference only. HealthSense never recommends
                    medicines or dosages.
                  </p>
                </div>
                <input
                  type="text"
                  placeholder="Past surgeries (comma-separated)"
                  value={surgeriesText}
                  onChange={(e) => setSurgeriesText(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-slate-50 px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />
                <textarea
                  rows={2}
                  placeholder="Emergency notes (e.g., pacemaker, prefers Hindi, mobility support)"
                  value={emergencyNotes}
                  onChange={(e) => setEmergencyNotes(e.target.value)}
                  className="w-full rounded-lg border border-slate-300 bg-slate-50 px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                />

                <label className="flex items-start gap-2 rounded-xl bg-slate-50 p-2.5 text-[11px] text-slate-700 dark:bg-slate-800 dark:text-slate-300">
                  <input
                    type="checkbox"
                    checked={medicalConsent}
                    onChange={(e) => setMedicalConsent(e.target.checked)}
                    className="mt-0.5 rounded border-slate-400 text-teal-600"
                  />
                  <span>
                    I grant explicit consent under the DPDP Act for HealthSense to encrypt and store
                    these medical details for symptom pre-filling and emergency summaries.
                  </span>
                </label>

                {medicalMsg && (
                  <div className="rounded-lg bg-emerald-50 px-3 py-2 text-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200">
                    {medicalMsg}
                  </div>
                )}
                {medicalErr && (
                  <div className="rounded-lg bg-rose-50 px-3 py-2 text-rose-800 dark:bg-rose-950/40 dark:text-rose-200">
                    {medicalErr}
                  </div>
                )}

                <button
                  type="submit"
                  disabled={saving}
                  className="w-full inline-flex items-center justify-center gap-1.5 rounded-xl bg-teal-600 px-4 py-2 font-semibold text-white hover:bg-teal-700 disabled:opacity-50"
                >
                  <Lock className="h-3.5 w-3.5" aria-hidden="true" />
                  {saving ? 'Encrypting & Saving...' : 'Save Encrypted Medical Profile'}
                </button>
              </form>
            )}
          </div>
        )}

        {tab === 'contacts' && (
          <div className="space-y-3 text-xs">
            {!currentUser ? (
              <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-center space-y-2 dark:border-slate-700 dark:bg-slate-800">
                <p className="text-slate-700 dark:text-slate-200">
                  Sign in to add prioritized E.164 emergency contacts for urgent alerts.
                </p>
                <button
                  type="button"
                  onClick={onOpenAuth}
                  className="rounded-xl bg-teal-600 px-4 py-2 font-semibold text-white hover:bg-teal-700"
                >
                  Sign In / Create Account
                </button>
              </div>
            ) : (
              <>
                {contacts.length === 0 ? (
                  <p className="text-slate-500">No emergency contacts added yet.</p>
                ) : (
                  <div className="space-y-2 max-h-40 overflow-y-auto">
                    {contacts.map((c) => (
                      <div
                        key={c.id}
                        className="flex items-center justify-between rounded-xl border border-slate-200 px-3 py-2 dark:border-slate-700"
                      >
                        <div>
                          <div className="font-semibold text-slate-900 dark:text-white">
                            #{c.priority_order} {c.name} ({c.relation})
                          </div>
                          <div className="text-slate-500">
                            {c.phone_e164} • Preferred: {c.preferred_channel.toUpperCase()}
                          </div>
                        </div>
                        <button
                          type="button"
                          aria-label={`Remove contact ${c.name}`}
                          onClick={() => handleRemoveContact(c.id)}
                          className="rounded-lg p-1.5 text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/40"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                    ))}
                  </div>
                )}

                {contactErr && (
                  <div className="rounded-lg bg-rose-50 px-3 py-2 text-rose-800 dark:bg-rose-950/40 dark:text-rose-200">
                    {contactErr}
                  </div>
                )}

                <form
                  onSubmit={handleAddContact}
                  className="border-t border-slate-200 pt-3 dark:border-slate-800 space-y-2"
                >
                  <div className="font-semibold text-slate-800 dark:text-slate-200">
                    Add Emergency Contact
                  </div>
                  <div className="grid grid-cols-2 gap-2">
                    <input
                      type="text"
                      required
                      placeholder="Contact name"
                      value={contactName}
                      onChange={(e) => setContactName(e.target.value)}
                      className="rounded-lg border border-slate-300 bg-slate-50 px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                    />
                    <input
                      type="text"
                      required
                      placeholder="Relation (e.g. Daughter, Spouse)"
                      value={contactRelation}
                      onChange={(e) => setContactRelation(e.target.value)}
                      className="rounded-lg border border-slate-300 bg-slate-50 px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                    />
                  </div>
                  <div className="grid grid-cols-3 gap-2">
                    <input
                      type="tel"
                      required
                      placeholder="+919876543210"
                      value={contactPhone}
                      onChange={(e) => setContactPhone(e.target.value)}
                      className="rounded-lg border border-slate-300 bg-slate-50 px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                    />
                    <input
                      type="number"
                      min="1"
                      max="10"
                      placeholder="Priority (1)"
                      value={contactPriority}
                      onChange={(e) => setContactPriority(e.target.value)}
                      className="rounded-lg border border-slate-300 bg-slate-50 px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                    />
                    <select
                      aria-label="Preferred contact channel"
                      value={contactChannel}
                      onChange={(e) =>
                        setContactChannel(e.target.value as 'call' | 'sms' | 'whatsapp')
                      }
                      className="rounded-lg border border-slate-300 bg-slate-50 px-2 py-1.5 dark:border-slate-700 dark:bg-slate-800"
                    >
                      <option value="sms">SMS</option>
                      <option value="whatsapp">WhatsApp</option>
                      <option value="call">Voice Call</option>
                    </select>
                  </div>
                  <button
                    type="submit"
                    disabled={saving || !contactName.trim() || !contactPhone.trim()}
                    className="w-full inline-flex items-center justify-center gap-1.5 rounded-xl bg-teal-600 px-3 py-2 font-semibold text-white hover:bg-teal-700 disabled:opacity-50"
                  >
                    <Plus className="h-3.5 w-3.5" aria-hidden="true" />
                    Add Emergency Contact
                  </button>
                </form>
              </>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
