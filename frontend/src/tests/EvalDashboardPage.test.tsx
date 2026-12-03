import { render, screen, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import { EvalDashboardPage } from '../pages/EvalDashboardPage';

describe('EvalDashboardPage', () => {
  beforeEach(() => {
    vi.restoreAllMocks();
  });

  it('renders emergency recall, accuracy, and confusion matrix', async () => {
    vi.spyOn(globalThis, 'fetch').mockResolvedValueOnce({
      ok: true,
      json: async () => ({
        total_cases: 56,
        correct_cases: 55,
        overall_accuracy: 0.9821,
        emergency_recall: 1.0,
        under_triaged_emergencies: 0,
        safety_guard_clean: true,
        safety_violations_count: 0,
        labels: ['mild', 'moderate', 'emergency'],
        per_class_metrics: {
          mild: { precision: 0.9412, recall: 1.0, f1: 0.9697, support: 16 },
          moderate: { precision: 1.0, recall: 0.9444, f1: 0.9714, support: 18 },
          emergency: { precision: 1.0, recall: 1.0, f1: 1.0, support: 22 },
        },
        confusion_matrix: {
          mild: { mild: 16, moderate: 0, emergency: 0 },
          moderate: { mild: 1, moderate: 17, emergency: 0 },
          emergency: { mild: 0, moderate: 0, emergency: 22 },
        },
        cases: [
          {
            id: 'E01',
            category: 'english_respiratory',
            expected: 'mild',
            predicted: 'mild',
            correct: true,
            is_emergency: false,
          },
        ],
      }),
    } as Response);

    render(<EvalDashboardPage onBackToTriage={vi.fn()} />);

    await waitFor(() =>
      expect(screen.getByText('Triage Safety & Accuracy Evaluation')).toBeInTheDocument(),
    );
    expect(screen.getAllByText('100.0%').length).toBeGreaterThanOrEqual(1);
    expect(screen.getByText('98.2%')).toBeInTheDocument();
    expect(screen.getByText('Confusion Matrix (Actual vs Predicted)')).toBeInTheDocument();
    expect(screen.getByText('100% Clean')).toBeInTheDocument();
  });
});
