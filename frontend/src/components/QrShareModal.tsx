import { useEffect, useState } from 'react';
import { QrCode, X } from 'lucide-react';
import QRCode from 'qrcode';
import type { DoctorVisitSummary } from '../types/triage';

interface QrShareModalProps {
  summary: DoctorVisitSummary;
  onClose: () => void;
}

export function QrShareModal({ summary, onClose }: QrShareModalProps) {
  const [dataUrl, setDataUrl] = useState<string>('');

  const payload = JSON.stringify({
    app: 'HealthSense',
    session: summary.session_id.slice(0, 8),
    urgency: summary.urgency_label,
    symptoms: summary.chief_symptoms.slice(0, 5),
    duration: summary.duration,
    severity: summary.severity,
    conditions: summary.existing_conditions,
    note: 'Not a medical diagnosis',
  });

  useEffect(() => {
    QRCode.toDataURL(payload, { width: 220, margin: 2 })
      .then(setDataUrl)
      .catch(() => setDataUrl(''));
  }, [payload]);

  return (
    <div
      role="dialog"
      aria-modal="true"
      aria-label="QR code doctor summary"
      className="fixed inset-0 z-50 flex items-center justify-center bg-slate-950/60 p-4"
    >
      <div className="w-full max-w-sm rounded-2xl border border-slate-200 bg-white p-6 shadow-xl dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center justify-between">
          <div className="flex items-center gap-2 font-bold text-slate-900 dark:text-white">
            <QrCode className="h-5 w-5 text-teal-600" aria-hidden="true" />
            <span>Share Summary QR</span>
          </div>
          <button
            type="button"
            onClick={onClose}
            aria-label="Close QR modal"
            className="rounded-lg p-1 text-slate-500 hover:bg-slate-100 dark:hover:bg-slate-800"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <p className="mt-2 text-xs text-slate-600 dark:text-slate-300">
          Scan on a clinician or caregiver device to view a compact non-diagnostic summary. Generated
          100% locally in your browser.
        </p>

        <div className="mt-4 flex justify-center rounded-xl bg-white p-3 border border-slate-100">
          {dataUrl ? (
            <img src={dataUrl} alt="Doctor summary QR code" className="h-48 w-48" />
          ) : (
            <div className="h-48 w-48 flex items-center justify-center text-xs text-slate-500">
              Generating QR...
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
