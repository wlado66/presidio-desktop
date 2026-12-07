import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import '../i18n';
import { mockApi } from '../testUtils';
import { BatchPage } from './BatchPage';

afterEach(() => vi.unstubAllGlobals());

test('przeglądarka: wgrywa pliki, uruchamia wsad i pokazuje raport z ZIP', async () => {
  const fetchMock = mockApi({
    'POST /api/documents/upload': () => [{ id: 'a1' }, { id: 'b2' }],
    'POST /api/batch': () => ({ id: 'job1', status: 'queued', progress: 0, total: 2 }),
    'GET /api/preferences/masking': () => ({ style: 'blackout', block_length: 8 }),
    'GET /api/jobs/job1': () => ({
      id: 'job1',
      kind: 'batch',
      status: 'done',
      progress: 2,
      total: 2,
      ref: null,
      message: null,
      result: {
        files: 2,
        ok: 1,
        batch: 'wsadxyz',
        zip: 'wyniki_anonimizacji.zip',
        rows: [
          {
            plik: 'a.docx',
            status: 'ok',
            kod: 'ok',
            wykrycia: 3,
            typy: 'PL_PESEL: 3',
            eksport: '',
            oryginał_bez_zmian: 'tak',
            pozostałe_wartości: 0,
          },
          {
            plik: 'b.txt',
            status: 'do sprawdzenia',
            kod: 'check',
            wykrycia: 1,
            typy: 'PERSON: 1',
            eksport: '',
            oryginał_bez_zmian: 'tak',
            pozostałe_wartości: 1,
          },
        ],
      },
    }),
  });
  render(<BatchPage />);
  await waitFor(() =>
    expect(screen.getByRole('radio', { name: /Czarne zacienienie/ })).toBeChecked(),
  );
  const input = screen.getByLabelText('Wybierz pliki') as HTMLInputElement;
  fireEvent.change(input, {
    target: { files: [new File(['x'], 'a.docx'), new File(['y'], 'b.txt')] },
  });
  expect(screen.getByText('Wybrano plików: 2')).toBeInTheDocument();
  await waitFor(() => expect(screen.getByRole('button', { name: 'Rozpocznij' })).toBeEnabled());
  fireEvent.click(screen.getByRole('button', { name: 'Rozpocznij' }));
  expect(await screen.findByText('Gotowe: 1 z 2 plików bez uwag.')).toBeInTheDocument();
  expect(screen.getByText('do sprawdzenia')).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Pobierz wyniki (ZIP)' })).toBeInTheDocument();
  const batchCall = fetchMock.mock.calls.find(([u]) => String(u) === '/api/batch');
  const body = JSON.parse(String(batchCall![1]!.body));
  expect(body.item_ids).toEqual(['a1', 'b2']);
  expect(body.masking).toEqual({ style: 'blackout', block_length: 8 }); // z ustawień użytkownika
});
