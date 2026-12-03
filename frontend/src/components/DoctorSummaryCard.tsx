import { useState } from 'react';
import { ClipboardCheck, Download, Loader2, QrCode } from 'lucide-react';
import { downloadSummaryPdf } from '../api/client';
import type { DoctorVisitSummary, TriageResult } from '../types/triage';
import { QrShareModal } from './QrShareModal';

interface DoctorSummaryCardProps {
  summary: DoctorVisitSummary;
  fullResult?: TriageResult;
  privacyMode?: boolean;
}

export function DoctorSummaryCard({
  summary,
  fullResult,
  privacyMode = false,
}: DoctorSummaryCardProps) {
  const [downloading, setDownloading] = useState(false);
  const [pdfError, setPdfError] = useState<string | null>(null);
  const [showQr, setShowQr] = useState(false);

  const handleDownloadPdf = async () => {
    setDownloading(true);
    setPdfError(null);
    try {
      const blob = await downloadSummaryPdf(summary.session_id, {
        privacyMode,
        result: fullResult,
      });
      const url = URL.createObjectURL(blob);
      const link = document.createElement('a');
      link.href = url;
      link.download = `healthsense-summary-${summary.session_id.slice(0, 8)}.pdf`;
      document.body.appendChild(link);
      link.click();
      link.remove();
      URL.revokeObjectURL(url);
    } catch (err) {
      setPdfError(err instanceof Error ? err.message : 'PDF download failed.');
    } finally {
      setDownloading(false);
    }
  };

  return (
    <section
      aria-label="Doctor visit summary"
      className="rounded-2xl border border-slate-200 bg-white p-6 shadow-sm dark:border-slate-800 dark:bg-slate-900"
    >
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4 dark:border-slate-800">
        <div className="flex items-center gap-2.5">
          <ClipboardCheck className="h-5 w-5 text-teal-600" aria-hidden="true" />
          <div>
            <h2 className="text-base font-bold text-slate-900 dark:text-white">
              Doctor-Visit Summary
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              Session {summary.session_id.slice(0, 8)} • {new Date(summary.generated_at).toLocaleString()}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <button
            type="button"
            onClick={() => setShowQr(true)}
            className="inline-flex items-center gap-1.5 rounded-xl border border-slate-200 bg-white px-3.5 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
          >
            <QrCode className="h-3.5 w-3.5 text-teal-600" aria-hidden="true" />
            Share QR
          </button>
          <button
            type="button"
            onClick={handleDownloadPdf}
            disabled={downloading}
            className="inline-flex items-center gap-2 rounded-xl bg-teal-600 px-4 py-2 text-xs font-semibold text-white shadow-sm hover:bg-teal-700 disabled:opacity-50 focus:outline-none focus-visible:ring-2 focus-visible:ring-teal-500"
          >
            {downloading ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
                Preparing PDF...
              </>
            ) : (
              <>
                <Download className="h-3.5 w-3.5" aria-hidden="true" />
                Download PDF
              </>
            )}
          </button>
        </div>
      </div>

      {showQr && <QrShareModal summary={summary} onClose={() => setShowQr(false)} />}

      {pdfError && (
        <div role="alert" className="mt-3 rounded-xl bg-rose-50 px-3 py-2 text-xs text-rose-700 dark:bg-rose-950/50 dark:text-rose-200">
          {pdfError}
        </div>
      )}

      <dl className="mt-4 grid gap-3 sm:grid-cols-2 text-sm">
        <div>
          <dt className="text-xs font-semibold uppercase text-slate-500 dark:text-slate-400">
            Reported Symptoms
          </dt>
          <dd className="mt-0.5 text-slate-900 dark:text-slate-100">
            {summary.chief_symptoms.join(', ') || 'Not specified'}
          </dd>
        </div>

        <div>
          <dt className="text-xs font-semibold uppercase text-slate-500 dark:text-slate-400">
            Duration & Severity
          </dt>
          <dd className="mt-0.5 text-slate-900 dark:text-slate-100">
            {summary.duration} • {summary.severity}
          </dd>
        </div>

        <div>
          <dt className="text-xs font-semibold uppercase text-slate-500 dark:text-slate-400">
            Urgency Classification
          </dt>
          <dd className="mt-0.5 font-semibold text-slate-900 dark:text-slate-100">
            {summary.urgency_label}
          </dd>
        </div>

        <div>
          <dt className="text-xs font-semibold uppercase text-slate-500 dark:text-slate-400">
            Existing Conditions
          </dt>
          <dd className="mt-0.5 text-slate-900 dark:text-slate-100">
            {summary.existing_conditions.length > 0
              ? summary.existing_conditions.join(', ')
              : 'None reported'}
          </dd>
        </div>
      </dl>

      {Object.keys(summary.follow_up_qa).length > 0 && (
        <div className="mt-4 border-t border-slate-100 pt-4 dark:border-slate-800">
          <h3 className="text-xs font-semibold uppercase text-slate-500 dark:text-slate-400 mb-2">
            Follow-up Responses
          </h3>
          <div className="grid gap-2 sm:grid-cols-2 text-xs">
            {Object.entries(summary.follow_up_qa).map(([key, value]) => (
              <div
                key={key}
                className="rounded-xl bg-slate-50 px-3 py-2 dark:bg-slate-800/70"
              >
                <span className="font-semibold capitalize text-slate-600 dark:text-slate-300">
                  {key.replaceAll('_', ' ')}:
                </span>{' '}
                <span className="text-slate-800 dark:text-slate-100">{value}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </section>
  );
}
