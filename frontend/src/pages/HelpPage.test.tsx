import { render, screen } from '@testing-library/react';
import { expect, test } from 'vitest';
import '../i18n';
import { HelpPage } from './HelpPage';

test('pokazuje ostrzeżenie i zasady pracy z plikami', () => {
  render(<HelpPage />);
  expect(screen.getByRole('heading', { name: 'Pomoc' })).toBeInTheDocument();
  expect(screen.getByText(/nie gwarantuje znalezienia wszystkich danych/)).toBeInTheDocument();
  expect(
    screen.getByRole('heading', { name: 'Oryginał, plik roboczy, eksport' }),
  ).toBeInTheDocument();
});
