import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import '../i18n';
import { mockApi } from '../testUtils';
import { TablesPage } from './TablesPage';

afterEach(() => vi.unstubAllGlobals());

const SUMMARY = {
  id: 't1',
  filename: 'lista.xlsx',
  size: 100,
  sha256: 'a'.repeat(64),
  source_path: null,
  created_at: '2026-11-28T10:00:00Z',
  updated_at: '2026-11-28T10:00:00Z',
  status: 'new',
  error: null,
  profile_id: null,
  detections: 0,
  exports: [],
  warnings: [],
  expires_at: '2026-11-29T10:00:00Z',
};

const VIEW = {
  item_id: 't1',
  filename: 'lista.xlsx',
  state: {
    profile_id: 1,
    tables: [
      {
        index: 0,
        sheet: 'Lista',
        rows: 1,
        columns: [
          { index: 0, name: 'Nazwisko', entity: 'PERSON', source: 'header', share: 0, filled: 1 },
          { index: 1, name: 'PESEL', entity: 'PL_PESEL', source: 'values', share: 1, filled: 1 },
          { index: 2, name: 'Uwagi', entity: null, source: null, share: 0, filled: 1 },
        ],
        preview: [['Kowalski', '44051401359', 'bez uwag']],
      },
    ],
    rules: [
      { table: 0, column: 0, entity: 'PERSON', operator: { type: 'replace', params: {} } },
      { table: 0, column: 1, entity: 'PL_PESEL', operator: { type: 'replace', params: {} } },
    ],
  },
};

function setup() {
  return mockApi({
    'GET /api/documents': () => [SUMMARY, { ...SUMMARY, id: 'd1', filename: 'umowa.docx' }],
    'GET /api/tables/t1': () => VIEW,
    'PUT /api/tables/t1/rules': (_u, i) => ({
      ...VIEW,
      state: { ...VIEW.state, rules: JSON.parse(String(i?.body)).rules },
    }),
    'POST /api/tables/t1/preview': () => ({
      tables: [{ index: 0, rows: [['<PERSON>', '<PL_PESEL>', 'bez uwag']] }],
    }),
    'GET /api/preferences/note': () => ({
      udip: false,
      basis: 'privacy',
      person: '',
      secret_name: '',
      custom_text: '',
    }),
    'PUT /api/preferences/note': (_u, i) => JSON.parse(String(i?.body)),
    'GET /api/footnotes': () => [],
    'POST /api/notes/preview': () => ({ lines: [] }),
    'POST /api/tables/t1/export': () => ({
      export: {
        filename: 'lista_zanonimizowany.xlsx',
        created_at: '2026-11-28T10:01:00Z',
        saved_to: null,
        original_unchanged: true,
        leaked_values: 0,
        note_added: false,
        note_file: null,
        note_values: 0,
      },
      download_url: '/api/documents/t1/exports/lista_zanonimizowany.xlsx',
    }),
  });
}

async function selectFile() {
  fireEvent.click(await screen.findByRole('combobox', { name: 'Plik' }));
  // Na liście są tylko tabele, bez dokumentu DOCX.
  expect(screen.queryByRole('option', { name: 'umowa.docx' })).not.toBeInTheDocument();
  fireEvent.click(await screen.findByRole('option', { name: 'lista.xlsx' }));
}

test('pokazuje wykryte kolumny i podgląd przed/po', async () => {
  setup();
  render(<TablesPage />);
  await selectFile();
  expect(await screen.findByText('Lista (1 wierszy danych)')).toBeInTheDocument();
  expect(screen.getByText('PERSON · z nagłówka')).toBeInTheDocument();
  expect(screen.getByText('PL_PESEL · 100%')).toBeInTheDocument();
  expect(screen.getByText('Oryginał (bez zmian)')).toBeInTheDocument();
  expect(screen.getByText('44051401359')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Pokaż podgląd po' }));
  expect(await screen.findByText('<PL_PESEL>')).toBeInTheDocument();
  expect(screen.queryByText('44051401359')).not.toBeInTheDocument();
});

test('zmiana kolumny zapisuje reguły, eksport pokazuje weryfikację', async () => {
  const fetchMock = setup();
  render(<TablesPage />);
  await selectFile();
  fireEvent.click(await screen.findByRole('combobox', { name: 'Typ danych w kolumnie Nazwisko' }));
  fireEvent.click(await screen.findByRole('option', { name: 'Nie anonimizuj' }));
  await waitFor(() =>
    expect(
      fetchMock.mock.calls.some(([u, i]) => String(u).endsWith('/rules') && i?.method === 'PUT'),
    ).toBe(true),
  );
  const put = fetchMock.mock.calls.find(([u]) => String(u).endsWith('/rules'));
  expect(JSON.parse(String(put![1]!.body)).rules.map((r: { column: number }) => r.column)).toEqual([
    1,
  ]);

  fireEvent.click(screen.getByRole('button', { name: 'Eksportuj zanonimizowaną tabelę' }));
  expect(await screen.findByText(/Oryginał bez zmian/)).toBeInTheDocument();
  const exp = fetchMock.mock.calls.find(([u]) => String(u).endsWith('/export'));
  expect(JSON.parse(String(exp![1]!.body)).rules).toHaveLength(1);
});
