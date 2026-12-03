import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect } from 'vitest';
import App from '../App';

describe('App landing and navigation', () => {
  it('renders disclaimer, dark mode toggle, and navigates to symptom input', () => {
    render(<App />);

    expect(screen.getByText(/This is not a medical diagnosis/i)).toBeInTheDocument();
    const startBtn = screen.getByRole('button', { name: /Start symptom check/i });
    fireEvent.click(startBtn);

    expect(screen.getByLabelText(/Describe your symptoms/i)).toBeInTheDocument();

    const themeBtn = screen.getByRole('button', { name: /Switch to dark mode/i });
    fireEvent.click(themeBtn);
    expect(document.documentElement.classList.contains('dark')).toBe(true);
  });
});
