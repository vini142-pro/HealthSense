import { useEffect, useState, type FormEvent } from 'react';
import {
  AlertTriangle,
  Building2,
  CalendarCheck,
  CheckSquare,
  Clock,
  ExternalLink,
  HelpCircle,
  MapPin,
  Search,
  Stethoscope,
  X,
} from 'lucide-react';
import {
  bookAppointment,
  cancelAppointment,
  fetchDoctorsDirectory,
  listAppointments,
  rescheduleAppointment,
} from '../api/client';
import type {
  AppointmentItem,
  DoctorDirectoryResponse,
  DoctorListItem,
  FamilyProfile,
  TriageResult,
  UserAccount,
} from '../types/triage';

interface DoctorDirectoryModalProps {
  currentUser: UserAccount | null;
  selectedProfile: FamilyProfile | null;
  triageResult: TriageResult | null;
  sessionId: string | null;
  onClose: () => void;
}

type DirectoryTab = 'find' | 'appointments';

const CITIES = ['Delhi', 'Mumbai', 'Bengaluru', 'Hyderabad', 'Chennai', 'Pune', 'Kolkata'];
const SPECIALTIES = [
  'General Physician',
  'Cardiologist',
  'Dermatologist',
  'Gastroenterologist',
  'Pulmonologist',
  'Neurologist',
  'Pediatrician',
  'Orthopedist',
  'ENT Specialist',
  'Gynecologist',
  'Urologist',
  'Ophthalmologist',
];

export function DoctorDirectoryModal({
  currentUser,
  selectedProfile,
  triageResult,
  sessionId,
  onClose,
}: DoctorDirectoryModalProps) {
  const [tab, setTab] = useState<DirectoryTab>('find');
  const [city, setCity] = useState('Delhi');
  const [pincode, setPincode] = useState('');
  const [coords, setCoords] = useState<{ lat: number; lng: number } | null>(null);
  const [specialty, setSpecialty] = useState('');
  const [language, setLanguage] = useState('');
  const [maxFee, setMaxFee] = useState('');
  const [maxDistance, setMaxDistance] = useState('');
  const [availableToday, setAvailableToday] = useState(false);

  const [directory, setDirectory] = useState<DoctorDirectoryResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Booking drawer state
  const [selectedDoctor, setSelectedDoctor] = useState<DoctorListItem | null>(null);
  const [selectedSlotId, setSelectedSlotId] = useState<string>('');
  const [patientName, setPatientName] = useState(
    selectedProfile?.label ?? currentUser?.full_name ?? '',
  );
  const [patientPhone, setPatientPhone] = useState(currentUser?.phone ?? '');
  const [channel, setChannel] = useState<'sms' | 'whatsapp' | 'email'>('sms');
  const [shareTriage, setShareTriage] = useState(Boolean(triageResult));
  const [shareMedical, setShareMedical] = useState(false);
  const [bookingBusy, setBookingBusy] = useState(false);

  // Appointments tab state
  const [appointments, setAppointments] = useState<AppointmentItem[]>([]);
  const [guestIds, setGuestIds] = useState<string[]>([]);
  const [rescheduleTarget, setRescheduleTarget] = useState<{
    appt: AppointmentItem;
    doctor: DoctorListItem | null;
  } | null>(null);
  const [rescheduleSlotId, setRescheduleSlotId] = useState('');

  const loadDirectory = async (overrideCoords?: { lat: number; lng: number } | null) => {
    setLoading(true);
    setError(null);
    const activeCoords = overrideCoords !== undefined ? overrideCoords : coords;
    try {
      const res = await fetchDoctorsDirectory({
        specialty: specialty || undefined,
        language: language || undefined,
        city: activeCoords || pincode.trim() ? undefined : city,
        pincode: pincode.trim() || undefined,
        lat: activeCoords?.lat ?? null,
        lng: activeCoords?.lng ?? null,
        max_distance_km: maxDistance ? Number(maxDistance) : undefined,
        max_fee: maxFee ? Number(maxFee) : undefined,
        available_today: availableToday,
        session_id: sessionId,
        urgency: triageResult?.urgency,
        symptoms: triageResult?.doctor_summary.chief_symptoms.join(' '),
      });
      setDirectory(res);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load doctors directory.');
    } finally {
      setLoading(false);
    }
  };

  const loadAppointments = async (extraIds?: string[]) => {
    const ids = extraIds ?? guestIds;
    try {
      const rows = await listAppointments({
        session_id: sessionId,
        ids: ids.length > 0 ? ids : undefined,
      });
      setAppointments(rows);
    } catch {
      // ignore if unauthenticated guest with no appointments
    }
  };

  useEffect(() => {
    loadDirectory();
    loadAppointments();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  const handleRequestLocation = () => {
    if (typeof navigator === 'undefined' || !navigator.geolocation) {
      setError('Geolocation not available — choose a city or enter a pincode instead.');
      return;
    }
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        const nextCoords = { lat: pos.coords.latitude, lng: pos.coords.longitude };
        setCoords(nextCoords);
        loadDirectory(nextCoords);
      },
      () => {
        setError('Location permission denied — using city/pincode lookup instead.');
      },
      { timeout: 4000 },
    );
  };

  const handleConfirmBooking = async (e: FormEvent) => {
    e.preventDefault();
    if (!selectedDoctor || !selectedSlotId || !patientName.trim()) return;
    setBookingBusy(true);
    setError(null);
    try {
      const booked = await bookAppointment({
        doctor_id: selectedDoctor.id,
        slot_id: selectedSlotId,
        patient_name: patientName.trim(),
        patient_phone: patientPhone.trim() || undefined,
        profile_id: selectedProfile?.id ?? null,
        session_id: sessionId,
        share_triage_summary: shareTriage,
        share_medical_profile: shareMedical,
        confirmation_channel: channel,
      });
      const updatedIds = [...guestIds, booked.id];
      setGuestIds(updatedIds);
      setAppointments((prev) => [booked, ...prev]);
      setSelectedDoctor(null);
      setSelectedSlotId('');
      setTab('appointments');
      loadDirectory();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Booking failed.');
    } finally {
      setBookingBusy(false);
    }
  };

  const handleCancelAppointment = async (apptId: string) => {
    const updated = await cancelAppointment(apptId);
    setAppointments((prev) => prev.map((a) => (a.id === apptId ? updated : a)));
    loadDirectory();
  };

  const handleOpenReschedule = async (appt: AppointmentItem) => {
    const docMatch = directory?.doctors.find((d) => d.id === appt.doctor_id) ?? null;
    setRescheduleTarget({ appt, doctor: docMatch });
    setRescheduleSlotId(docMatch?.slots[0]?.id ?? '');
  };

  const handleConfirmReschedule = async () => {
    if (!rescheduleTarget || !rescheduleSlotId) return;
    const updated = await rescheduleAppointment(rescheduleTarget.appt.id, rescheduleSlotId);
    setAppointments((prev) => prev.map((a) => (a.id === updated.id ? updated : a)));
    setRescheduleTarget(null);
    loadDirectory();
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Nearby doctors and appointment booking"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-3 sm:p-4"
    >
      <div className="w-full max-w-4xl max-h-[90vh] overflow-y-auto rounded-2xl border border-slate-200 bg-white p-5 sm:p-6 shadow-xl dark:border-slate-800 dark:bg-slate-900 space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2 font-bold text-slate-900 dark:text-white">
            <Stethoscope className="h-5 w-5 text-teal-600" aria-hidden="true" />
            <span>Nearby Doctors & Appointments</span>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close doctors directory"
            className="rounded-lg p-1 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex gap-2 border-b border-slate-200 pb-2 text-xs font-semibold dark:border-slate-800">
          <button
            type="button"
            onClick={() => setTab('find')}
            className={`rounded-lg px-3 py-1.5 ${
              tab === 'find'
                ? 'bg-teal-600 text-white'
                : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'
            }`}
          >
            Find & Book Doctor
          </button>
          <button
            type="button"
            onClick={() => {
              setTab('appointments');
              loadAppointments();
            }}
            className={`rounded-lg px-3 py-1.5 ${
              tab === 'appointments'
                ? 'bg-teal-600 text-white'
                : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'
            }`}
          >
            My Appointments ({appointments.length})
          </button>
        </div>

        {error && (
          <div
            role="alert"
            className="rounded-xl border border-rose-300 bg-rose-50 px-3 py-2 text-xs text-rose-800 dark:border-rose-800 dark:bg-rose-950/50 dark:text-rose-200"
          >
            {error}
          </div>
        )}

        {tab === 'find' && (
          <div className="space-y-4">
            {directory?.urgent_er_first && (
              <div className="rounded-2xl border-2 border-rose-500 bg-rose-50 p-4 text-xs text-rose-950 dark:bg-rose-950/40 dark:text-rose-100 space-y-2">
                <div className="flex items-center gap-2 font-bold text-rose-800 dark:text-rose-200">
                  <AlertTriangle className="h-4 w-4" aria-hidden="true" />
                  <span>{directory.urgent_er_notice}</span>
                </div>
                <div className="grid gap-2 sm:grid-cols-3">
                  {directory.er_hospitals.map((h) => (
                    <div
                      key={h.name}
                      className="rounded-xl border border-rose-200 bg-white p-2.5 dark:border-rose-900 dark:bg-slate-900"
                    >
                      <div className="font-bold text-slate-900 dark:text-white">{h.name}</div>
                      <div className="text-slate-500">
                        {h.distance_km} km • Tel: {h.phone}
                      </div>
                      <a
                        href={h.directions_url}
                        target="_blank"
                        rel="noreferrer"
                        className="mt-1 inline-flex items-center gap-1 font-semibold text-rose-700 hover:underline dark:text-rose-300"
                      >
                        ER Directions <ExternalLink className="h-3 w-3" />
                      </a>
                    </div>
                  ))}
                </div>
              </div>
            )}

            {directory && directory.recommended_specialties.length > 0 && (
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="font-semibold text-slate-700 dark:text-slate-300">
                  Recommended from triage:
                </span>
                {directory.recommended_specialties.map((spec) => (
                  <button
                    key={spec}
                    type="button"
                    onClick={() => {
                      setSpecialty(spec);
                    }}
                    className={`rounded-full px-3 py-1 font-semibold transition ${
                      specialty === spec
                        ? 'bg-teal-600 text-white'
                        : 'bg-teal-50 text-teal-800 hover:bg-teal-100 dark:bg-teal-950/50 dark:text-teal-200'
                    }`}
                  >
                    {spec}
                  </button>
                ))}
              </div>
            )}

            {/* Filters + Location / Manual City-Pincode Fallback */}
            <div className="rounded-xl border border-slate-200 bg-slate-50 p-3.5 dark:border-slate-800 dark:bg-slate-800/60 space-y-3 text-xs">
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={handleRequestLocation}
                  className="inline-flex items-center gap-1 rounded-lg border border-teal-600 bg-white px-2.5 py-1.5 font-semibold text-teal-700 hover:bg-teal-50 dark:bg-slate-900 dark:text-teal-300"
                >
                  <MapPin className="h-3.5 w-3.5" aria-hidden="true" />
                  {coords ? 'GPS Active' : 'Use My Location'}
                </button>
                <select
                  aria-label="Filter by city"
                  value={city}
                  onChange={(e) => {
                    setCity(e.target.value);
                    setCoords(null);
                  }}
                  className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-900"
                >
                  {CITIES.map((c) => (
                    <option key={c} value={c}>
                      {c}
                    </option>
                  ))}
                </select>
                <input
                  type="text"
                  placeholder="Or Pincode (e.g. 110001)"
                  value={pincode}
                  onChange={(e) => {
                    setPincode(e.target.value);
                    setCoords(null);
                  }}
                  className="w-40 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-900"
                />
                <select
                  aria-label="Filter by specialty"
                  value={specialty}
                  onChange={(e) => setSpecialty(e.target.value)}
                  className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-900"
                >
                  <option value="">All Specialties</option>
                  {SPECIALTIES.map((s) => (
                    <option key={s} value={s}>
                      {s}
                    </option>
                  ))}
                </select>
                <select
                  aria-label="Filter by language"
                  value={language}
                  onChange={(e) => setLanguage(e.target.value)}
                  className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-900"
                >
                  <option value="">Any Language</option>
                  <option value="Hindi">Hindi</option>
                  <option value="English">English</option>
                  <option value="Tamil">Tamil</option>
                  <option value="Telugu">Telugu</option>
                  <option value="Marathi">Marathi</option>
                  <option value="Bengali">Bengali</option>
                  <option value="Kannada">Kannada</option>
                </select>
              </div>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-3">
                  <input
                    type="number"
                    placeholder="Max Fee ₹"
                    value={maxFee}
                    onChange={(e) => setMaxFee(e.target.value)}
                    className="w-28 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-900"
                  />
                  <input
                    type="number"
                    placeholder="Max km"
                    value={maxDistance}
                    onChange={(e) => setMaxDistance(e.target.value)}
                    className="w-24 rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-900"
                  />
                  <label className="inline-flex items-center gap-1.5 text-slate-700 dark:text-slate-200">
                    <input
                      type="checkbox"
                      checked={availableToday}
                      onChange={(e) => setAvailableToday(e.target.checked)}
                    />
                    Available Today
                  </label>
                </div>
                <button
                  type="button"
                  onClick={() => loadDirectory()}
                  disabled={loading}
                  className="inline-flex items-center gap-1 rounded-lg bg-teal-600 px-3.5 py-1.5 font-semibold text-white hover:bg-teal-700 disabled:opacity-50"
                >
                  <Search className="h-3.5 w-3.5" aria-hidden="true" />
                  {loading ? 'Searching...' : 'Search Doctors'}
                </button>
              </div>
            </div>

            {/* Selected Doctor Booking Drawer */}
            {selectedDoctor && (
              <form
                onSubmit={handleConfirmBooking}
                className="rounded-2xl border-2 border-teal-500 bg-teal-50/70 p-4 dark:bg-teal-950/30 space-y-3 text-xs"
              >
                <div className="flex items-center justify-between">
                  <div>
                    <div className="font-bold text-slate-900 dark:text-white">
                      Book with {selectedDoctor.name} ({selectedDoctor.specialization})
                    </div>
                    <div className="text-slate-600 dark:text-slate-300">
                      {selectedDoctor.clinic_name} • Fee ₹{selectedDoctor.fee_inr}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={() => setSelectedDoctor(null)}
                    className="text-slate-500 hover:text-slate-900"
                  >
                    Cancel
                  </button>
                </div>

                <div>
                  <span className="block font-semibold mb-1">Choose Available Slot:</span>
                  <div className="flex flex-wrap gap-1.5">
                    {selectedDoctor.slots.map((slot) => (
                      <button
                        key={slot.id}
                        type="button"
                        onClick={() => setSelectedSlotId(slot.id)}
                        className={`rounded-lg border px-2.5 py-1 font-medium ${
                          selectedSlotId === slot.id
                            ? 'border-teal-700 bg-teal-600 text-white'
                            : 'border-slate-300 bg-white text-slate-800 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200'
                        }`}
                      >
                        {new Date(slot.slot_start).toLocaleString([], {
                          month: 'short',
                          day: 'numeric',
                          hour: '2-digit',
                          minute: '2-digit',
                        })}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="grid sm:grid-cols-3 gap-2">
                  <input
                    type="text"
                    required
                    placeholder="Patient full name"
                    value={patientName}
                    onChange={(e) => setPatientName(e.target.value)}
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-900"
                  />
                  <input
                    type="tel"
                    placeholder="Phone (+919876543210)"
                    value={patientPhone}
                    onChange={(e) => setPatientPhone(e.target.value)}
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-900"
                  />
                  <select
                    aria-label="Confirmation channel"
                    value={channel}
                    onChange={(e) => setChannel(e.target.value as 'sms' | 'whatsapp' | 'email')}
                    className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-900"
                  >
                    <option value="sms">SMS Confirmation</option>
                    <option value="whatsapp">WhatsApp Confirmation</option>
                    <option value="email">Email Confirmation</option>
                  </select>
                </div>

                <div className="space-y-1.5 rounded-xl bg-white p-3 dark:bg-slate-900">
                  <div className="font-semibold text-slate-800 dark:text-slate-200">
                    Consent to Share Visit Context:
                  </div>
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={shareTriage}
                      onChange={(e) => setShareTriage(e.target.checked)}
                    />
                    <span>Attach HealthSense Triage Summary to this appointment</span>
                  </label>
                  <label className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      disabled={!currentUser || !selectedProfile}
                      checked={shareMedical}
                      onChange={(e) => setShareMedical(e.target.checked)}
                    />
                    <span>
                      Attach encrypted Medical Profile (allergies, conditions, reference medicines)
                      {!currentUser && ' — requires signed-in account'}
                    </span>
                  </label>
                </div>

                <button
                  type="submit"
                  disabled={bookingBusy || !selectedSlotId || !patientName.trim()}
                  className="w-full inline-flex items-center justify-center gap-1.5 rounded-xl bg-teal-600 px-4 py-2.5 font-semibold text-white hover:bg-teal-700 disabled:opacity-50"
                >
                  <CalendarCheck className="h-4 w-4" aria-hidden="true" />
                  {bookingBusy ? 'Confirming Slot...' : 'Confirm Appointment'}
                </button>
              </form>
            )}

            {/* Bookable DEMO Doctors */}
            <div className="space-y-2.5">
              {(directory?.doctors ?? []).map((doc) => (
                <div
                  key={doc.id}
                  className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-slate-200 p-3.5 text-xs dark:border-slate-700"
                >
                  <div className="space-y-1">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-bold text-sm text-slate-900 dark:text-white">
                        {doc.name}
                      </span>
                      {doc.is_demo && (
                        <span className="rounded bg-amber-100 px-1.5 py-0.5 text-[10px] font-bold text-amber-900 dark:bg-amber-950/60 dark:text-amber-200">
                          DEMO
                        </span>
                      )}
                      {doc.available_today && (
                        <span className="rounded bg-emerald-100 px-1.5 py-0.5 text-[10px] font-semibold text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-200">
                          Available Today
                        </span>
                      )}
                    </div>
                    <div className="text-slate-600 dark:text-slate-300">
                      {doc.specialization} • {doc.clinic_name}, {doc.city} ({doc.pincode})
                      {doc.distance_km !== null ? ` • ${doc.distance_km} km away` : ''}
                    </div>
                    <div className="text-slate-500">
                      Languages: {doc.languages.join(', ')} • Fee: ₹{doc.fee_inr}
                      {doc.rating ? ` • ★ ${doc.rating}` : ''}
                    </div>
                  </div>
                  <button
                    type="button"
                    disabled={doc.slots.length === 0}
                    onClick={() => {
                      setSelectedDoctor(doc);
                      setSelectedSlotId(doc.slots[0]?.id ?? '');
                    }}
                    className="rounded-xl bg-teal-600 px-3.5 py-2 font-semibold text-white hover:bg-teal-700 disabled:opacity-50"
                  >
                    {doc.slots.length > 0 ? `Book (${doc.slots.length} slots)` : 'Full'}
                  </button>
                </div>
              ))}
            </div>

            {/* Separate Nearby Clinics (not bookable) */}
            {directory && directory.nearby_clinics.length > 0 && (
              <div className="border-t border-slate-200 pt-4 dark:border-slate-800 space-y-2">
                <h3 className="flex items-center gap-1.5 text-xs font-bold uppercase tracking-wider text-slate-500">
                  <Building2 className="h-3.5 w-3.5" aria-hidden="true" />
                  {directory.nearby_clinics_label}
                </h3>
                <div className="grid gap-2 sm:grid-cols-3 text-xs">
                  {directory.nearby_clinics.map((c) => (
                    <div
                      key={c.name}
                      className="rounded-xl border border-slate-200 bg-slate-50 p-3 dark:border-slate-700 dark:bg-slate-800/50"
                    >
                      <div className="font-semibold text-slate-900 dark:text-white">{c.name}</div>
                      <div className="text-slate-500">
                        {c.address} • {c.distance_km} km
                      </div>
                      <div className="text-slate-500">Tel: {c.phone}</div>
                      <a
                        href={c.directions_url}
                        target="_blank"
                        rel="noreferrer"
                        className="mt-1 inline-flex items-center gap-1 font-medium text-teal-700 hover:underline dark:text-teal-300"
                      >
                        Directions <ExternalLink className="h-3 w-3" />
                      </a>
                    </div>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {tab === 'appointments' && (
          <div className="space-y-4 text-xs">
            {appointments.length === 0 ? (
              <p className="text-slate-500">No booked appointments yet.</p>
            ) : (
              appointments.map((appt) => (
                <div
                  key={appt.id}
                  className="rounded-2xl border border-slate-200 p-4 dark:border-slate-700 space-y-3"
                >
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <div>
                      <div className="flex items-center gap-2 font-bold text-sm text-slate-900 dark:text-white">
                        <span>{appt.doctor_name}</span>
                        <span
                          className={`rounded-full px-2 py-0.5 text-[10px] uppercase font-bold ${
                            appt.status === 'cancelled'
                              ? 'bg-rose-100 text-rose-800'
                              : 'bg-emerald-100 text-emerald-800'
                          }`}
                        >
                          {appt.status}
                        </span>
                      </div>
                      <div className="text-slate-600 dark:text-slate-300">
                        {appt.doctor_specialization} • {appt.clinic_name}
                      </div>
                      <div className="mt-1 flex items-center gap-1.5 font-medium text-teal-700 dark:text-teal-300">
                        <Clock className="h-3.5 w-3.5" />
                        {new Date(appt.slot_start).toLocaleString()}
                      </div>
                    </div>

                    {appt.status !== 'cancelled' && (
                      <div className="flex items-center gap-2">
                        <button
                          type="button"
                          onClick={() => handleOpenReschedule(appt)}
                          className="rounded-lg border border-slate-300 px-2.5 py-1 font-semibold hover:bg-slate-50 dark:border-slate-700 dark:hover:bg-slate-800"
                        >
                          Reschedule
                        </button>
                        <button
                          type="button"
                          onClick={() => handleCancelAppointment(appt.id)}
                          className="rounded-lg border border-rose-300 px-2.5 py-1 font-semibold text-rose-700 hover:bg-rose-50 dark:border-rose-800 dark:text-rose-300"
                        >
                          Cancel
                        </button>
                      </div>
                    )}
                  </div>

                  <div className="rounded-xl bg-slate-50 p-2.5 text-[11px] text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                    <div>Confirmation: {appt.confirmation_detail}</div>
                    <div>
                      Reminders: {appt.reminder_24h_status} • {appt.reminder_2h_status}
                    </div>
                  </div>

                  {rescheduleTarget?.appt.id === appt.id && (
                    <div className="rounded-xl border border-teal-400 bg-teal-50/70 p-3 space-y-2 dark:bg-teal-950/30">
                      <div className="font-semibold">Pick a new slot for {appt.doctor_name}:</div>
                      <select
                        aria-label="New reschedule slot"
                        value={rescheduleSlotId}
                        onChange={(e) => setRescheduleSlotId(e.target.value)}
                        className="w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 dark:border-slate-700 dark:bg-slate-900"
                      >
                        {(rescheduleTarget.doctor?.slots ?? []).map((s) => (
                          <option key={s.id} value={s.id}>
                            {new Date(s.slot_start).toLocaleString()}
                          </option>
                        ))}
                      </select>
                      <div className="flex gap-2">
                        <button
                          type="button"
                          onClick={handleConfirmReschedule}
                          disabled={!rescheduleSlotId}
                          className="rounded-lg bg-teal-600 px-3 py-1.5 font-semibold text-white"
                        >
                          Confirm New Time
                        </button>
                        <button
                          type="button"
                          onClick={() => setRescheduleTarget(null)}
                          className="rounded-lg border border-slate-300 px-3 py-1.5"
                        >
                          Close
                        </button>
                      </div>
                    </div>
                  )}

                  <div className="grid gap-3 sm:grid-cols-2">
                    <div className="rounded-xl border border-slate-200 p-3 dark:border-slate-700 space-y-1.5">
                      <div className="flex items-center gap-1.5 font-semibold text-slate-900 dark:text-white">
                        <CheckSquare className="h-3.5 w-3.5 text-teal-600" />
                        What to Carry
                      </div>
                      <ul className="list-disc pl-4 space-y-1 text-slate-600 dark:text-slate-300">
                        {appt.what_to_carry_checklist.map((item) => (
                          <li key={item}>{item}</li>
                        ))}
                      </ul>
                    </div>
                    <div className="rounded-xl border border-slate-200 p-3 dark:border-slate-700 space-y-1.5">
                      <div className="flex items-center gap-1.5 font-semibold text-slate-900 dark:text-white">
                        <HelpCircle className="h-3.5 w-3.5 text-indigo-600" />
                        Questions to Ask Your Doctor
                      </div>
                      <ul className="list-disc pl-4 space-y-1 text-slate-600 dark:text-slate-300">
                        {appt.suggested_questions.map((q) => (
                          <li key={q}>{q}</li>
                        ))}
                      </ul>
                    </div>
                  </div>
                </div>
              ))
            )}
          </div>
        )}
      </div>
    </div>
  );
}
