import { useEffect, useState, type FormEvent } from 'react';
import { Calendar, LogOut, Stethoscope, X } from 'lucide-react';
import {
  fetchDoctorDashboardAppointments,
  getDoctorToken,
  loginDoctor,
  setDoctorToken,
} from '../api/client';
import type { DoctorDashboardAppointment, DoctorListItem } from '../types/triage';

interface DoctorDashboardModalProps {
  onClose: () => void;
}

export function DoctorDashboardModal({ onClose }: DoctorDashboardModalProps) {
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [doctor, setDoctor] = useState<DoctorListItem | null>(null);
  const [appointments, setAppointments] = useState<DoctorDashboardAppointment[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadAppts = async () => {
    setLoading(true);
    setError(null);
    try {
      const rows = await fetchDoctorDashboardAppointments();
      setAppointments(rows);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to load appointments.');
      setDoctorToken(null);
      setDoctor(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (getDoctorToken()) {
      loadAppts();
    }
  }, []);

  const handleLogin = async (e: FormEvent) => {
    e.preventDefault();
    setLoading(true);
    setError(null);
    try {
      const res = await loginDoctor({ email, password });
      setDoctorToken(res.access_token);
      setDoctor(res.doctor);
      await loadAppts();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Doctor login failed.');
    } finally {
      setLoading(false);
    }
  };

  const handleLogout = () => {
    setDoctorToken(null);
    setDoctor(null);
    setAppointments([]);
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Doctor appointment dashboard"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4"
    >
      <div className="w-full max-w-2xl max-h-[88vh] overflow-y-auto rounded-2xl border border-slate-200 bg-white p-6 shadow-xl dark:border-slate-800 dark:bg-slate-900 space-y-4">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 font-bold text-slate-900 dark:text-white">
            <Stethoscope className="h-5 w-5 text-indigo-600" aria-hidden="true" />
            <span>Clinician / Doctor Dashboard</span>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close doctor dashboard"
            className="rounded-lg p-1 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="h-4 w-4" />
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

        {!getDoctorToken() ? (
          <form onSubmit={handleLogin} className="space-y-3 text-xs">
            <p className="text-slate-600 dark:text-slate-300">
              Sign in as a registered clinician to view upcoming appointments and patient-consented
              triage summaries.
            </p>
            <div className="rounded-xl bg-amber-50 px-3 py-2 text-amber-900 dark:bg-amber-950/40 dark:text-amber-200 flex items-center justify-between gap-2">
              <span>
                Demo Doctor Login: <strong>dr.ananya@demo.healthsense.local</strong>
              </span>
              <button
                type="button"
                onClick={() => {
                  setEmail('dr.ananya@demo.healthsense.local');
                  setPassword('DoctorDemo123!');
                }}
                className="rounded-lg border border-amber-400 bg-white px-2.5 py-1 font-semibold text-amber-900 hover:bg-amber-100"
              >
                Fill Demo Credentials
              </button>
            </div>
            <input
              type="email"
              required
              placeholder="Clinician email"
              value={email}
              onChange={(e) => setEmail(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 dark:border-slate-700 dark:bg-slate-800"
            />
            <input
              type="password"
              required
              placeholder="Password"
              value={password}
              onChange={(e) => setPassword(e.target.value)}
              className="w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 dark:border-slate-700 dark:bg-slate-800"
            />
            <button
              type="submit"
              disabled={loading}
              className="w-full rounded-xl bg-indigo-600 px-4 py-2.5 font-semibold text-white hover:bg-indigo-700 disabled:opacity-50"
            >
              {loading ? 'Signing in...' : 'Sign In to Doctor Portal'}
            </button>
          </form>
        ) : (
          <div className="space-y-3 text-xs">
            <div className="flex items-center justify-between rounded-xl bg-indigo-50 px-3.5 py-2.5 dark:bg-indigo-950/40">
              <div>
                <div className="font-bold text-indigo-950 dark:text-indigo-100">
                  {doctor?.name ?? 'Signed-in Clinician'}
                </div>
                <div className="text-indigo-700 dark:text-indigo-300">
                  {doctor ? `${doctor.specialization} • ${doctor.clinic_name}` : 'Upcoming schedule'}
                </div>
              </div>
              <button
                type="button"
                onClick={handleLogout}
                className="inline-flex items-center gap-1 rounded-lg border border-indigo-300 bg-white px-2.5 py-1 font-semibold text-indigo-800 dark:border-indigo-700 dark:bg-slate-900 dark:text-indigo-200"
              >
                <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
                Sign Out
              </button>
            </div>

            {appointments.length === 0 ? (
              <p className="text-slate-500">No upcoming patient appointments scheduled yet.</p>
            ) : (
              <div className="space-y-2.5">
                {appointments.map((item) => (
                  <div
                    key={item.id}
                    className="rounded-xl border border-slate-200 p-3.5 dark:border-slate-700 space-y-2"
                  >
                    <div className="flex items-center justify-between font-bold text-slate-900 dark:text-white">
                      <span>Patient: {item.patient_name}</span>
                      <span className="inline-flex items-center gap-1 text-teal-700 dark:text-teal-300">
                        <Calendar className="h-3.5 w-3.5" aria-hidden="true" />
                        {new Date(item.slot_start).toLocaleString()}
                      </span>
                    </div>
                    <div className="text-[11px] text-slate-500">{item.consent_note}</div>

                    {item.triage_summary_snapshot && (
                      <div className="rounded-lg bg-slate-50 p-2.5 dark:bg-slate-800/70 space-y-1">
                        <div className="font-semibold">Attached Triage Summary:</div>
                        <div>
                          Symptoms:{' '}
                          {Array.isArray(item.triage_summary_snapshot.chief_symptoms)
                            ? item.triage_summary_snapshot.chief_symptoms.join(', ')
                            : 'See summary'}
                        </div>
                        <div>
                          Urgency: {String(item.triage_summary_snapshot.urgency_label ?? '')}
                        </div>
                      </div>
                    )}

                    {item.medical_profile_snapshot && (
                      <div className="rounded-lg bg-emerald-50 p-2.5 text-emerald-950 dark:bg-emerald-950/30 dark:text-emerald-100">
                        <div className="font-semibold">Consented Medical Background:</div>
                        <div>
                          Blood Group:{' '}
                          {String(item.medical_profile_snapshot.blood_group ?? 'Not specified')}
                        </div>
                      </div>
                    )}
                  </div>
                ))}
              </div>
            )}
          </div>
        )}
      </div>
    </div>
  );
}
