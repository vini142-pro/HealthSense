import { useEffect, useState } from 'react';
import { Download, FileText, Lock, ShieldAlert, Trash2, X } from 'lucide-react';
import {
  deleteMyAccount,
  exportMyData,
  listAuditLogs,
  listConsents,
  recordConsent,
} from '../api/client';
import type { AuditLogItem, ConsentRecord, UserAccount } from '../types/triage';

interface PrivacyCenterModalProps {
  currentUser: UserAccount | null;
  onAccountDeleted: () => void;
  onClose: () => void;
}

type PrivacyTab = 'policy' | 'consents' | 'audit';

export function PrivacyCenterModal({
  currentUser,
  onAccountDeleted,
  onClose,
}: PrivacyCenterModalProps) {
  const [tab, setTab] = useState<PrivacyTab>('policy');
  const [consents, setConsents] = useState<ConsentRecord[]>([]);
  const [auditLogs, setAuditLogs] = useState<AuditLogItem[]>([]);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const [busy, setBusy] = useState(false);
  const [statusMessage, setStatusMessage] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!currentUser) return;
    listConsents().then(setConsents).catch(() => undefined);
    listAuditLogs().then(setAuditLogs).catch(() => undefined);
  }, [currentUser]);

  const latestConsentState = (type: ConsentRecord['consent_type']): boolean => {
    const match = consents.find((c) => c.consent_type === type);
    return Boolean(match?.granted);
  };

  const handleToggleConsent = async (type: ConsentRecord['consent_type'], nextGranted: boolean) => {
    setBusy(true);
    setError(null);
    try {
      const updated = await recordConsent({ consent_type: type, granted: nextGranted });
      setConsents((prev) => [updated, ...prev]);
      setStatusMessage(
        `Consent updated for ${type.replace(/_/g, ' ')} (${nextGranted ? 'granted' : 'withdrawn'}).`,
      );
      listAuditLogs().then(setAuditLogs).catch(() => undefined);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to update consent.');
    } finally {
      setBusy(false);
    }
  };

  const handleExport = async () => {
    setBusy(true);
    setError(null);
    try {
      const bundle = await exportMyData();
      const blob = new Blob([JSON.stringify(bundle, null, 2)], { type: 'application/json' });
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `healthsense-data-export-${new Date().toISOString().slice(0, 10)}.json`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      URL.revokeObjectURL(url);
      setStatusMessage('Personal and medical data export downloaded cleanly.');
      listAuditLogs().then(setAuditLogs).catch(() => undefined);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Export failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleDeleteAccount = async () => {
    setBusy(true);
    setError(null);
    try {
      await deleteMyAccount();
      onAccountDeleted();
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Unable to delete account.');
      setBusy(false);
    }
  };

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="Privacy policy and DPDP controls"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4"
    >
      <div className="w-full max-w-2xl max-h-[88vh] overflow-y-auto rounded-2xl border border-slate-200 bg-white p-6 shadow-xl dark:border-slate-800 dark:bg-slate-900 space-y-5">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 font-bold text-slate-900 dark:text-white">
            <Lock className="h-5 w-5 text-indigo-600" aria-hidden="true" />
            <span>Privacy Policy & DPDP Controls</span>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close privacy center"
            className="rounded-lg p-1 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex gap-2 border-b border-slate-200 pb-2 text-xs font-medium dark:border-slate-800">
          <button
            type="button"
            onClick={() => setTab('policy')}
            className={`rounded-lg px-3 py-1.5 ${
              tab === 'policy'
                ? 'bg-indigo-600 text-white'
                : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'
            }`}
          >
            DPDP Privacy Policy
          </button>
          <button
            type="button"
            onClick={() => setTab('consents')}
            className={`rounded-lg px-3 py-1.5 ${
              tab === 'consents'
                ? 'bg-indigo-600 text-white'
                : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'
            }`}
          >
            Consent & Data Rights
          </button>
          <button
            type="button"
            onClick={() => setTab('audit')}
            className={`rounded-lg px-3 py-1.5 ${
              tab === 'audit'
                ? 'bg-indigo-600 text-white'
                : 'text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-slate-800'
            }`}
          >
            Access Audit Log
          </button>
        </div>

        {statusMessage && (
          <div className="rounded-xl bg-emerald-50 px-3 py-2 text-xs text-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200">
            {statusMessage}
          </div>
        )}
        {error && (
          <div
            role="alert"
            className="rounded-xl border border-rose-300 bg-rose-50 px-3 py-2 text-xs text-rose-800 dark:border-rose-800 dark:bg-rose-950/50 dark:text-rose-200"
          >
            {error}
          </div>
        )}

        {tab === 'policy' && (
          <div className="space-y-3 text-xs text-slate-700 dark:text-slate-300 leading-relaxed">
            <div className="flex items-start gap-2 rounded-xl bg-slate-50 p-3 dark:bg-slate-800/70">
              <FileText className="h-4 w-4 text-teal-600 shrink-0 mt-0.5" aria-hidden="true" />
              <div>
                <h3 className="font-semibold text-slate-900 dark:text-white">
                  Digital Personal Data Protection (DPDP Act, India) Alignment
                </h3>
                <p className="mt-1">
                  HealthSense acts strictly as a personal health-triage support tool and not a
                  diagnostic or prescribing clinician. Personal health profiles require your
                  explicit consent prior to storage.
                </p>
              </div>
            </div>
            <ul className="list-disc pl-5 space-y-1.5">
              <li>
                <strong>Field-Level Encryption at Rest:</strong> Blood group, allergies, chronic
                conditions, current medicines, past surgeries, and emergency notes are encrypted
                using symmetric Fernet (AES-128-CBC + HMAC-SHA256) before writing to the database.
              </li>
              <li>
                <strong>Zero Plain-Text Medical Logging:</strong> Application logs automatically redact
                symptom descriptions, answers, OTP codes, passwords, and medical profile fields.
              </li>
              <li>
                <strong>Reference-Only Medication Storage:</strong> Any current medicines list you
                record is stored solely to pre-fill clinician summaries and emergency alerts; HealthSense
                never recommends medicines or dosages.
              </li>
              <li>
                <strong>Guest / Zero-Storage Mode:</strong> You may run triage sessions without
                creating an account, with Privacy Mode keeping session data out of server storage.
              </li>
              <li>
                <strong>Right to Access, Consent Withdrawal & Erasure:</strong> Signed-in users can
                withdraw consent, inspect every access event in the Audit Log, download a complete
                JSON export, or permanently delete their account and all health records at any time.
              </li>
            </ul>
          </div>
        )}

        {tab === 'consents' && (
          <div className="space-y-4 text-xs">
            {!currentUser ? (
              <div className="rounded-xl bg-amber-50 p-4 text-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
                You are currently using Guest / Zero-Storage Mode. Sign in with an account to manage
                consent preferences, export data, or delete saved records.
              </div>
            ) : (
              <>
                <div className="space-y-2">
                  {(
                    [
                      {
                        type: 'medical_data_storage',
                        title: 'Encrypted Medical Profile Storage',
                        desc: 'Allow HealthSense to store encrypted blood group, allergies, conditions, surgeries, and current medicines list for you and your family profiles.',
                      },
                      {
                        type: 'emergency_contact_sharing',
                        title: 'Emergency Contact Alerting',
                        desc: 'Allow sharing saved medical notes and emergency summary with your listed emergency contacts if an urgent emergency triggers.',
                      },
                      {
                        type: 'privacy_policy',
                        title: 'Privacy Policy Acknowledgement (2026-01-dpdp)',
                        desc: 'Acknowledge HealthSense DPDP data handling and non-diagnostic health information terms.',
                      },
                    ] as const
                  ).map((item) => {
                    const active = latestConsentState(item.type);
                    return (
                      <div
                        key={item.type}
                        className="flex items-center justify-between gap-3 rounded-xl border border-slate-200 p-3 dark:border-slate-700"
                      >
                        <div>
                          <div className="font-semibold text-slate-900 dark:text-white">
                            {item.title}
                          </div>
                          <p className="text-slate-500 dark:text-slate-400">{item.desc}</p>
                        </div>
                        <button
                          type="button"
                          disabled={busy}
                          onClick={() => handleToggleConsent(item.type, !active)}
                          className={`shrink-0 rounded-lg px-3 py-1.5 font-semibold ${
                            active
                              ? 'bg-emerald-600 text-white hover:bg-emerald-700'
                              : 'border border-slate-300 bg-slate-50 text-slate-700 hover:bg-slate-100 dark:border-slate-600 dark:bg-slate-800 dark:text-slate-200'
                          }`}
                        >
                          {active ? 'Granted' : 'Grant'}
                        </button>
                      </div>
                    );
                  })}
                </div>

                <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 pt-4 dark:border-slate-800">
                  <button
                    type="button"
                    disabled={busy}
                    onClick={handleExport}
                    className="inline-flex items-center gap-1.5 rounded-xl bg-teal-600 px-4 py-2 font-semibold text-white hover:bg-teal-700 disabled:opacity-50"
                  >
                    <Download className="h-3.5 w-3.5" aria-hidden="true" />
                    Export My Data (JSON)
                  </button>

                  {!confirmDelete ? (
                    <button
                      type="button"
                      disabled={busy}
                      onClick={() => setConfirmDelete(true)}
                      className="inline-flex items-center gap-1.5 rounded-xl border border-rose-300 px-4 py-2 font-semibold text-rose-700 hover:bg-rose-50 dark:border-rose-800 dark:text-rose-300 dark:hover:bg-rose-950/40"
                    >
                      <Trash2 className="h-3.5 w-3.5" aria-hidden="true" />
                      Delete My Account & Data
                    </button>
                  ) : (
                    <div className="flex items-center gap-2 rounded-xl border border-rose-400 bg-rose-50 px-3 py-2 dark:border-rose-700 dark:bg-rose-950/50">
                      <ShieldAlert className="h-4 w-4 text-rose-600" aria-hidden="true" />
                      <span className="text-rose-800 dark:text-rose-200">Confirm erasure?</span>
                      <button
                        type="button"
                        disabled={busy}
                        onClick={handleDeleteAccount}
                        className="rounded-lg bg-rose-600 px-2.5 py-1 font-semibold text-white hover:bg-rose-700"
                      >
                        Yes, Erase
                      </button>
                      <button
                        type="button"
                        onClick={() => setConfirmDelete(false)}
                        className="rounded-lg border border-slate-300 px-2 py-1 text-slate-700 dark:text-slate-200"
                      >
                        Cancel
                      </button>
                    </div>
                  )}
                </div>
              </>
            )}
          </div>
        )}

        {tab === 'audit' && (
          <div className="space-y-2 text-xs">
            {!currentUser ? (
              <div className="rounded-xl bg-amber-50 p-4 text-amber-900 dark:bg-amber-950/40 dark:text-amber-200">
                Sign in to inspect your personal audit trail.
              </div>
            ) : auditLogs.length === 0 ? (
              <p className="text-slate-500 dark:text-slate-400">No audit events recorded yet.</p>
            ) : (
              <div className="max-h-64 overflow-y-auto rounded-xl border border-slate-200 dark:border-slate-700 divide-y divide-slate-200 dark:divide-slate-800">
                {auditLogs.map((log) => (
                  <div key={log.id} className="flex items-center justify-between px-3 py-2">
                    <div>
                      <span className="font-semibold text-slate-900 dark:text-white">
                        {log.action}
                      </span>{' '}
                      <span className="text-slate-500">
                        ({log.resource_type} #{log.resource_id.slice(0, 8)})
                      </span>
                    </div>
                    <div className="text-[11px] text-slate-400">
                      {new Date(log.created_at).toLocaleString()}
                    </div>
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
