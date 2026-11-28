import { fireEvent, render, screen } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import '../i18n';
import { mockApi } from '../testUtils';
import { DeanonymizePage } from './DeanonymizePage';

afterEach(() => vi.unstubAllGlobals());

test('odszyfrowuje tekst kluczem', async () => {
  const fetchMock = mockApi({
    'GET /api/permissions': () => ({ permissions: ['anonymize', 'deanonymize'] }),
    'POST /api/deanonymize': () => ({
      text: 'Wniosek złożył Jan Kowalski.',
      items: [{ start: 15, end: 27, text: 'Jan Kowalski' }],
      candidates: 1,
      failed: 0,
    }),
  });
  render(<DeanonymizePage />);
  const input = await screen.findByRole('textbox', { name: 'Tekst zanonimizowany' });
  await vi.waitFor(() => expect(input).not.toBeDisabled());
  fireEvent.change(input, { target: { value: 'Wniosek złożył abc.' } });
  fireEvent.change(screen.getByLabelText(/^Klucz/), { target: { value: 'k'.repeat(16) } });
  fireEvent.click(screen.getByRole('button', { name: 'Odszyfruj' }));
  expect(
    await screen.findByText('Odszyfrowano 1 z 1 zaszyfrowanych wartości.'),
  ).toBeInTheDocument();
  expect(screen.getByDisplayValue('Wniosek złożył Jan Kowalski.')).toBeInTheDocument();
  const call = fetchMock.mock.calls.find(([u]) => String(u).endsWith('/deanonymize'));
  expect(JSON.parse(String(call![1]!.body)).key).toBe('k'.repeat(16));
});

test('bez uprawnienia pola są zablokowane', async () => {
  mockApi({ 'GET /api/permissions': () => ({ permissions: ['anonymize'] }) });
  render(<DeanonymizePage />);
  expect(await screen.findByText(/Nie masz uprawnienia do deanonimizacji/)).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Odszyfruj' })).toBeDisabled();
});
