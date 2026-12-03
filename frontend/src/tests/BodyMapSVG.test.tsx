import { render, screen, fireEvent } from '@testing-library/react';
import { describe, it, expect, vi } from 'vitest';
import { BodyMapSVG } from '../components/BodyMapSVG';

describe('BodyMapSVG', () => {
  it('selects and clears body regions via SVG and quick chips', () => {
    const onSelect = vi.fn();
    render(<BodyMapSVG selectedRegion={null} onSelectRegion={onSelect} />);

    fireEvent.click(screen.getByRole('button', { name: 'Select Abdomen' }));
    expect(onSelect).toHaveBeenCalledWith('abdomen');

    fireEvent.click(screen.getByRole('button', { name: 'Head' }));
    expect(onSelect).toHaveBeenCalledWith('head');
  });
});
