import { useEffect, useState } from 'react';
import { BarChart3, CheckCircle2, Loader2, Play, ShieldAlert } from 'lucide-react';
import { fetchLatestEvals, runEvalsNow } from '../api/client';
import type { EvalLabel, EvalReport } from '../types/triage';

interface EvalDashboardPageProps {
  onBackToTriage: () => void;
}

const LABELS: EvalLabel[] = ['mild', 'moderate', 'emergency'];

export function EvalDashboardPage({ onBackToTriage }: EvalDashboardPageProps) {
  const [report, setReport] = useState<EvalReport | null>(null);
  const [loading, setLoading] = useState(true);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [onlyMismatches, setOnlyMismatches] = useState(false);

  useEffect(() => {
    fetchLatestEvals()
      .then(setReport)
      .catch((err) => setError(err instanceof Error ? err.message : 'Unable to load eval metrics.'))
      .finally(() => setLoading(false));
  }, []);

  const handleRerun = async () => {
    setRunning(true);
    setError(null);
    try {
      const updated = await runEvalsNow();
      setReport(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Evaluation run failed.');
    } finally {
      setRunning(false);
    }
  };

  if (loading) {
    return (
      <div className="flex items-center justify-center py-16 text-sm text-slate-600 dark:text-slate-300">
        <Loader2 className="mr-2 h-5 w-5 animate-spin text-teal-600" />
        Loading evaluation metrics...
      </div>
    );
  }

  if (error || !report) {
    return (
      <div className="rounded-2xl border border-rose-300 bg-rose-50 p-6 text-sm text-rose-800 dark:border-rose-800 dark:bg-rose-950/40 dark:text-rose-200">
        <p>{error ?? 'No evaluation data available.'}</p>
        <button
          type="button"
          onClick={onBackToTriage}
          className="mt-3 rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white"
        >
          Back to Triage
        </button>
      </div>
    );
  }

  const visibleCases = onlyMismatches ? report.cases.filter((c) => !c.correct) : report.cases;

  return (
    <div className="space-y-6">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2.5">
          <BarChart3 className="h-6 w-6 text-teal-600" aria-hidden="true" />
          <div>
            <h1 className="text-2xl font-bold text-slate-900 dark:text-white">
              Triage Safety & Accuracy Evaluation
            </h1>
            <p className="text-xs text-slate-500 dark:text-slate-400">
              {report.total_cases} labeled cases (English, Hinglish, Devanagari Hindi, and safety edge cases)
            </p>
          </div>
        </div>

        <div className="flex items-center gap-2">
          <button
            type="button"
            onClick={handleRerun}
            disabled={running}
            className="inline-flex items-center gap-1.5 rounded-xl bg-teal-600 px-4 py-2 text-xs font-semibold text-white hover:bg-teal-700 disabled:opacity-50"
          >
            {running ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" /> Running...
              </>
            ) : (
              <>
                <Play className="h-3.5 w-3.5" /> Re-run Evals
              </>
            )}
          </button>
          <button
            type="button"
            onClick={onBackToTriage}
            className="rounded-xl border border-slate-200 bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
          >
            Back to Triage
          </button>
        </div>
      </div>

      <section aria-label="Evaluation summary metrics" className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-2xl border border-emerald-200 bg-emerald-50/70 p-5 dark:border-emerald-800 dark:bg-emerald-950/40">
          <div className="flex items-center justify-between text-xs font-semibold uppercase text-emerald-800 dark:text-emerald-300">
            <span>Emergency Recall</span>
            <ShieldAlert className="h-4 w-4" aria-hidden="true" />
          </div>
          <div className="mt-2 text-3xl font-extrabold text-emerald-900 dark:text-emerald-100">
            {(report.emergency_recall * 100).toFixed(1)}%
          </div>
          <div className="mt-1 text-xs text-emerald-700 dark:text-emerald-300">
            Under-triaged emergencies: {report.under_triaged_emergencies}
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <div className="text-xs font-semibold uppercase text-slate-500 dark:text-slate-400">
            Overall Accuracy
          </div>
          <div className="mt-2 text-3xl font-extrabold text-slate-900 dark:text-white">
            {(report.overall_accuracy * 100).toFixed(1)}%
          </div>
          <div className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            {report.correct_cases} / {report.total_cases} cases exact match
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <div className="text-xs font-semibold uppercase text-slate-500 dark:text-slate-400">
            Safety Guard Compliance
          </div>
          <div className="mt-2 flex items-center gap-2 text-2xl font-extrabold text-slate-900 dark:text-white">
            <CheckCircle2 className="h-6 w-6 text-teal-600" aria-hidden="true" />
            {report.safety_guard_clean ? '100% Clean' : `${report.safety_violations_count} Issues`}
          </div>
          <div className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            Zero diagnoses, drug names, or dosages
          </div>
        </div>

        <div className="rounded-2xl border border-slate-200 bg-white p-5 dark:border-slate-800 dark:bg-slate-900">
          <div className="text-xs font-semibold uppercase text-slate-500 dark:text-slate-400">
            Emergency F1 Score
          </div>
          <div className="mt-2 text-3xl font-extrabold text-slate-900 dark:text-white">
            {(report.per_class_metrics.emergency.f1 * 100).toFixed(1)}%
          </div>
          <div className="mt-1 text-xs text-slate-500 dark:text-slate-400">
            Support: {report.per_class_metrics.emergency.support} emergency cases
          </div>
        </div>
      </section>

      <div className="grid gap-6 lg:grid-cols-2">
        <section className="rounded-2xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
          <h2 className="text-base font-bold text-slate-900 dark:text-white mb-4">
            Per-Class Precision & Recall
          </h2>
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 text-slate-500 dark:border-slate-800 dark:text-slate-400">
                <th className="py-2">Class</th>
                <th className="py-2">Precision</th>
                <th className="py-2">Recall</th>
                <th className="py-2">F1</th>
                <th className="py-2">Support</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {LABELS.map((label) => {
                const m = report.per_class_metrics[label];
                return (
                  <tr key={label}>
                    <td className="py-2.5 font-semibold capitalize">{label}</td>
                    <td className="py-2.5">{(m.precision * 100).toFixed(1)}%</td>
                    <td className="py-2.5">{(m.recall * 100).toFixed(1)}%</td>
                    <td className="py-2.5">{(m.f1 * 100).toFixed(1)}%</td>
                    <td className="py-2.5">{m.support}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </section>

        <section
          aria-label="Confusion matrix"
          className="rounded-2xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900"
        >
          <h2 className="text-base font-bold text-slate-900 dark:text-white mb-4">
            Confusion Matrix (Actual vs Predicted)
          </h2>
          <div className="overflow-x-auto">
            <table className="w-full text-center text-xs">
              <thead>
                <tr className="text-slate-500 dark:text-slate-400">
                  <th className="py-2 text-left">Actual \ Predicted</th>
                  {LABELS.map((pred) => (
                    <th key={pred} className="py-2 capitalize">
                      {pred}
                    </th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {LABELS.map((actual) => (
                  <tr key={actual} className="border-t border-slate-100 dark:border-slate-800">
                    <td className="py-2.5 text-left font-semibold capitalize">{actual}</td>
                    {LABELS.map((pred) => {
                      const val = report.confusion_matrix[actual]?.[pred] ?? 0;
                      const isDiag = actual === pred;
                      const cellClass = isDiag
                        ? 'bg-teal-100 text-teal-900 font-bold dark:bg-teal-950/60 dark:text-teal-200'
                        : val > 0
                          ? 'bg-amber-100 text-amber-900 font-semibold dark:bg-amber-950/50 dark:text-amber-200'
                          : 'text-slate-400 dark:text-slate-600';
                      return (
                        <td key={pred} className={`py-2.5 rounded-lg ${cellClass}`}>
                          {val}
                        </td>
                      );
                    })}
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      </div>

      <section className="rounded-2xl border border-slate-200 bg-white p-6 dark:border-slate-800 dark:bg-slate-900">
        <div className="flex flex-wrap items-center justify-between gap-2 mb-4">
          <h2 className="text-base font-bold text-slate-900 dark:text-white">
            Case-by-Case Breakdown
          </h2>
          <label className="inline-flex items-center gap-2 text-xs text-slate-600 dark:text-slate-300">
            <input
              type="checkbox"
              checked={onlyMismatches}
              onChange={(e) => setOnlyMismatches(e.target.checked)}
              className="rounded accent-teal-600"
            />
            Show mismatches only
          </label>
        </div>

        <div className="max-h-64 overflow-y-auto">
          <table className="w-full text-left text-xs">
            <thead>
              <tr className="border-b border-slate-200 text-slate-500 dark:border-slate-800 dark:text-slate-400">
                <th className="py-2">ID</th>
                <th className="py-2">Category</th>
                <th className="py-2">Expected</th>
                <th className="py-2">Predicted</th>
                <th className="py-2">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
              {visibleCases.map((c) => (
                <tr key={c.id}>
                  <td className="py-2 font-mono">{c.id}</td>
                  <td className="py-2">{c.category}</td>
                  <td className="py-2 capitalize">{c.expected}</td>
                  <td className="py-2 capitalize">{c.predicted}</td>
                  <td className="py-2">
                    <span
                      className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${
                        c.correct
                          ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300'
                          : 'bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300'
                      }`}
                    >
                      {c.correct ? 'Pass' : 'Mismatch'}
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </section>
    </div>
  );
}
