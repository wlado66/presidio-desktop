import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import '../i18n';
import { mockApi } from '../testUtils';
import { DocumentsPage } from './DocumentsPage';

afterEach(() => vi.unstubAllGlobals());

const SUMMARY = {
  id: 'abc',
  filename: 'umowa.docx',
  size: 100,
  sha256: 'f'.repeat(64),
  source_path: null,
  created_at: '2026-11-28T10:00:00Z',
  updated_at: '2026-11-28T10:00:00Z',
  status: 'review',
  error: null,
  profile_id: 1,
  detections: 1,
  exports: [],
  warnings: ['Pominięto (format nieobsługiwany, nie trafi do eksportu): skan.pdf'],
  expires_at: '2026-11-29T10:00:00Z',
};

const ITEM = {
  ...SUMMARY,
  segments: [
    {
      id: 'document:1',
      location: 'Treść, akapit 2',
      text: 'Klient: PESEL 44051401359',
      detections: [{ entity_type: 'PL_PESEL', start: 14, end: 25, score: 1 }],
    },
    { id: 'document:0', location: 'Treść, akapit 1', text: 'Umowa zlecenia', detections: [] },
  ],
};

function setup() {
  return mockApi({
    'GET /api/documents/info': () => ({
      extensions: ['.docx', '.xlsx', '.txt', '.csv'],
      mode: 'station',
      retention_hours: 24,
      max_upload_mb: 100,
    }),
    'GET /api/documents': () => [SUMMARY],
    'GET /api/documents/abc': () => ITEM,
    'PUT /api/documents/abc/detections': () => SUMMARY,
    'GET /api/preferences/note': () => ({
      udip: true,
      basis: 'privacy',
      person: 'Anna Urzędnik',
      secret_name: '',
      custom_text: '',
    }),
    'PUT /api/preferences/note': (_u, i) => JSON.parse(String(i?.body)),
    'GET /api/footnotes': () => [{ id: 1, name: 'Oświadczenia', text: 'Art. 24i ust. 1' }],
    'POST /api/notes/preview': () => ({
      lines: ['Wyłączenia jawności dokonał(a): Anna Urzędnik.'],
    }),
    'POST /api/documents/abc/export': () => ({
      export: {
        filename: 'umowa_zanonimizowany.docx',
        created_at: '2026-11-28T10:01:00Z',
        saved_to: null,
        original_unchanged: true,
        leaked_values: 0,
        note_added: true,
        note_file: null,
        note_values: 0,
      },
      download_url: '/api/documents/abc/exports/umowa_zanonimizowany.docx',
    }),
  });
}

test('pokazuje oryginał, plik roboczy i eksport oraz fragmenty z wykryciami', async () => {
  setup();
  render(<DocumentsPage />);
  fireEvent.click(await screen.findByRole('button', { name: /umowa\.docx/ }));
  expect(await screen.findByText('Oryginał (bez zmian)')).toBeInTheDocument();
  expect(screen.getByText('Plik roboczy')).toBeInTheDocument();
  expect(screen.getByText('Eksport')).toBeInTheDocument();
  expect(screen.getByText('Fragmenty z wykryciami (1)')).toBeInTheDocument();
  expect(screen.queryByText('Umowa zlecenia')).not.toBeInTheDocument();
  fireEvent.click(screen.getByRole('switch', { name: 'Pokaż wszystkie fragmenty' }));
  expect(screen.getByText('Umowa zlecenia')).toBeInTheDocument();
});

test('usunięcie wykrycia zapisuje przegląd, eksport pokazuje weryfikację', async () => {
  const fetchMock = setup();
  render(<DocumentsPage />);
  fireEvent.click(await screen.findByRole('button', { name: /umowa\.docx/ }));
  fireEvent.click(await screen.findByRole('button', { name: 'Usuń wykrycie' }));
  await waitFor(() =>
    expect(
      fetchMock.mock.calls.some(
        ([u, i]) => String(u).endsWith('/detections') && i?.method === 'PUT',
      ),
    ).toBe(true),
  );
  const put = fetchMock.mock.calls.find(([u]) => String(u).endsWith('/detections'));
  expect(JSON.parse(String(put![1]!.body)).detections).toEqual([]);

  fireEvent.click(screen.getByRole('button', { name: 'Eksportuj zanonimizowany plik' }));
  expect(await screen.findByText(/Oryginał bez zmian/)).toBeInTheDocument();
  expect(screen.getByText(/W eksporcie nie zostały wykryte wartości/)).toBeInTheDocument();
});

test('eksport wysyła przypis o wyłączeniu jawności i pokazuje uwagi do pliku', async () => {
  const fetchMock = setup();
  render(<DocumentsPage />);
  fireEvent.click(await screen.findByRole('button', { name: /umowa\.docx/ }));
  expect(await screen.findByText(/skan\.pdf/)).toBeInTheDocument();
  const udip = await screen.findByRole('checkbox', { name: /Dodaj przypis o wyłączeniu jawności/ });
  await waitFor(() => expect(udip).toBeChecked());
  expect(
    await screen.findByText(/Wyłączenia jawności dokonał\(a\): Anna Urzędnik/),
  ).toBeInTheDocument();
  fireEvent.click(screen.getByRole('checkbox', { name: 'Dodaj przypis własny' }));
  fireEvent.change(screen.getByRole('textbox', { name: /Treść przypisu własnego/ }), {
    target: { value: 'Oświadczenie majątkowe' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Eksportuj zanonimizowany plik' }));
  expect(await screen.findByText('Dodano przypis na końcu pliku')).toBeInTheDocument();
  const exp = fetchMock.mock.calls.find(([u]) => String(u).endsWith('/export'));
  expect(JSON.parse(String(exp![1]!.body)).note).toEqual({
    udip: true,
    basis: 'privacy',
    person: 'Anna Urzędnik',
    secret_name: '',
    custom_text: 'Oświadczenie majątkowe',
  });
});
