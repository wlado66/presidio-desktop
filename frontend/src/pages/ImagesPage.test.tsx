import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import '../i18n';
import { PROFILES, mockApi } from '../testUtils';
import { ImagesPage } from './ImagesPage';

afterEach(() => vi.unstubAllGlobals());

const SUMMARY = {
  id: 'img1',
  filename: 'wniosek.png',
  size: 100,
  sha256: 'a'.repeat(64),
  source_path: null,
  created_at: '2026-12-02T10:00:00Z',
  updated_at: '2026-12-02T10:00:00Z',
  status: 'review',
  error: null,
  profile_id: 1,
  detections: 2,
  exports: [],
  warnings: [],
  expires_at: '2026-12-03T10:00:00Z',
};

const TEXT = 'Wnioskodawca: Jan Kowalski, PESEL 44051401359.';

const ITEM = {
  ...SUMMARY,
  regions: [],
  segments: [
    {
      id: 'f0',
      location: 'Obraz (OCR)',
      text: TEXT,
      detections: [
        { entity_type: 'PERSON', start: 14, end: 26, score: 0.85 },
        { entity_type: 'PL_PESEL', start: 34, end: 45, score: 1 },
      ],
    },
  ],
};

const PAGES = [
  {
    index: 0,
    label: 'Obraz',
    width: 1000,
    height: 500,
    segment_id: 'f0',
    words: [
      { start: 0, end: 13, box: [0.05, 0.1, 0.2, 0.15] },
      { start: 14, end: 17, box: [0.22, 0.1, 0.27, 0.15] },
      { start: 18, end: 26, box: [0.28, 0.1, 0.4, 0.15] },
      { start: 34, end: 45, box: [0.5, 0.1, 0.7, 0.15] },
    ],
  },
];

function setup(overrides: Parameters<typeof mockApi>[0] = {}) {
  return mockApi({
    'GET /api/documents/info': () => ({
      extensions: ['.docx', '.pdf', '.png', '.jpg'],
      mode: 'station',
      retention_hours: 24,
      max_upload_mb: 100,
      ocr_available: true,
    }),
    'GET /api/documents': () => [
      SUMMARY,
      { ...SUMMARY, id: 'doc1', filename: 'umowa.docx' }, // dokument: nie na tym ekranie
    ],
    'GET /api/documents/img1': () => ITEM,
    'GET /api/documents/img1/pages': () => PAGES,
    'PUT /api/documents/img1/review': () => ITEM,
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
    'POST /api/documents/img1/export': () => ({
      export: {
        filename: 'wniosek_zanonimizowany.png',
        created_at: '2026-12-02T10:01:00Z',
        saved_to: null,
        original_unchanged: true,
        leaked_values: 0,
        note_added: false,
        note_file: null,
        note_values: 0,
      },
      download_url: '/api/documents/img1/exports/wniosek_zanonimizowany.png',
    }),
    ...overrides,
  });
}

function lastBody(fetchMock: ReturnType<typeof setup>, suffix: string, method = 'PUT') {
  const calls = fetchMock.mock.calls.filter(
    ([u, i]) => String(u).endsWith(suffix) && i?.method === method,
  );
  return calls.length ? JSON.parse(String(calls[calls.length - 1][1]!.body)) : null;
}

async function openImage() {
  fireEvent.click(await screen.findByRole('button', { name: /wniosek\.png/ }));
  return screen.findByTestId('page-sheet');
}

test('lista pokazuje tylko obrazy; oryginał obok podglądu wyniku i lista wykryć', async () => {
  setup();
  render(<ImagesPage />);
  expect(await screen.findByRole('button', { name: /wniosek\.png/ })).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: /umowa\.docx/ })).not.toBeInTheDocument();

  await openImage();
  expect(screen.getByText('Oryginał (bez zmian)')).toBeInTheDocument();
  expect(screen.getByText('Plik roboczy')).toBeInTheDocument();
  expect(screen.getByText('Eksport')).toBeInTheDocument();
  expect(screen.getByRole('img', { name: 'Podgląd strony 1' })).toHaveAttribute(
    'src',
    '/api/documents/img1/pages/0/image',
  );
  const preview = await screen.findByRole('img', { name: 'Podgląd wyniku, strona 1' });
  expect(preview.getAttribute('src')).toMatch(/^\/api\/documents\/img1\/pages\/0\/preview\?v=\d+$/);

  // typ i pewność wykryć
  expect(screen.getByRole('checkbox', { name: 'Anonimizuj „Jan Kowalski”' })).toBeChecked();
  expect(screen.getByRole('checkbox', { name: 'Anonimizuj „44051401359”' })).toBeChecked();
  expect(screen.getByText('85%')).toBeInTheDocument();
  expect(screen.getByText('100%')).toBeInTheDocument();
});

test('kliknięcie wykrycia na liście podświetla jego obszar na obrazie', async () => {
  setup();
  render(<ImagesPage />);
  await openImage();
  expect(screen.queryByTestId('detection-highlight')).not.toBeInTheDocument();
  fireEvent.click(screen.getByText('44051401359', { selector: 'td' }));
  const box = await screen.findByTestId('detection-highlight');
  expect(parseFloat(box.style.left)).toBeCloseTo(50);
  expect(parseFloat(box.style.width)).toBeCloseTo(20);

  // ponowne kliknięcie wyłącza podświetlenie
  fireEvent.click(screen.getByText('44051401359', { selector: 'td' }));
  await waitFor(() => expect(screen.queryByTestId('detection-highlight')).not.toBeInTheDocument());
});

test('odznaczenie wykrycia zapisuje przegląd i odświeża podgląd wyniku', async () => {
  const fetchMock = setup();
  render(<ImagesPage />);
  await openImage();
  const preview = await screen.findByRole('img', { name: 'Podgląd wyniku, strona 1' });
  const before = preview.getAttribute('src');

  fireEvent.click(screen.getByRole('checkbox', { name: 'Anonimizuj „Jan Kowalski”' }));
  await waitFor(() => expect(lastBody(fetchMock, '/review')?.action).toBe('exclude'));
  expect(lastBody(fetchMock, '/review').segments[0].detections[0].excluded).toBe(true);
  await waitFor(() =>
    expect(
      screen.getByRole('img', { name: 'Podgląd wyniku, strona 1' }).getAttribute('src'),
    ).not.toBe(before),
  );
});

test('przeciągnięcie na oryginale dodaje prostokąt do zakrycia', async () => {
  const fetchMock = setup();
  render(<ImagesPage />);
  const sheet = await openImage();
  sheet.getBoundingClientRect = () =>
    ({ left: 0, top: 0, width: 1000, height: 500, right: 1000, bottom: 500 }) as DOMRect;
  fireEvent.pointerDown(sheet, { button: 0, clientX: 100, clientY: 250, pointerId: 1 });
  fireEvent.pointerMove(sheet, { clientX: 400, clientY: 400, pointerId: 1 });
  fireEvent.pointerUp(sheet, { clientX: 400, clientY: 400, pointerId: 1 });
  await waitFor(() => expect(lastBody(fetchMock, '/review')?.action).toBe('add_area'));
  expect(lastBody(fetchMock, '/review').regions).toEqual([
    { page: 0, x0: 0.1, y0: 0.5, x1: 0.4, y1: 0.8 },
  ]);
});

test('eksport tworzy osobny plik i pokazuje weryfikację oryginału', async () => {
  const fetchMock = setup();
  render(<ImagesPage />);
  await openImage();
  fireEvent.click(screen.getByRole('button', { name: 'Eksportuj obraz z zakrytymi danymi' }));
  expect(await screen.findByText(/Oryginał bez zmian/)).toBeInTheDocument();
  expect(screen.getByText(/Pobierz wniosek_zanonimizowany\.png/)).toBeInTheDocument();
  expect(fetchMock.mock.calls.some(([u]) => String(u).endsWith('/img1/export'))).toBe(true);
});

test('przeciągnięty plik inny niż obraz jest odrzucany bez wysyłania', async () => {
  const fetchMock = setup();
  render(<ImagesPage />);
  await screen.findByRole('button', { name: /wniosek\.png/ });
  const zone = screen.getByText(/Przeciągnij tutaj obrazy/).parentElement!;
  const file = new File(['x'], 'umowa.docx');
  fireEvent.drop(zone, { dataTransfer: { files: [file] } });
  expect(await screen.findByText(/Pominięto: umowa\.docx/)).toBeInTheDocument();
  expect(fetchMock.mock.calls.some(([u]) => String(u).endsWith('/upload'))).toBe(false);
});

test('przeciągnięty obraz jest wgrywany i otwierany', async () => {
  const fetchMock = setup({
    'POST /api/documents/upload': () => [SUMMARY],
  });
  render(<ImagesPage />);
  await screen.findByRole('button', { name: /wniosek\.png/ });
  const zone = screen.getByText(/Przeciągnij tutaj obrazy/).parentElement!;
  fireEvent.drop(zone, { dataTransfer: { files: [new File(['x'], 'skan.JPG')] } });
  await waitFor(() =>
    expect(fetchMock.mock.calls.some(([u]) => String(u).endsWith('/upload'))).toBe(true),
  );
  expect(await screen.findByTestId('page-sheet')).toBeInTheDocument();
});

test('profil z szyfrowaniem: informacja o odwracalności i plik szyfrogramu przy eksporcie', async () => {
  const encrypting = [
    {
      ...PROFILES[0],
      default_operator: { type: 'encrypt', params: {} },
    },
  ];
  const fetchMock = setup({
    'GET /api/profiles': () => encrypting,
    'POST /api/documents/img1/export': () => ({
      export: {
        filename: 'wniosek_zanonimizowany.png',
        created_at: '2026-12-02T10:01:00Z',
        saved_to: null,
        original_unchanged: true,
        leaked_values: 0,
        note_added: false,
        note_file: null,
        note_values: 0,
        key_file: 'wniosek_zanonimizowany_szyfrogram.json',
      },
      download_url: '/api/documents/img1/exports/wniosek_zanonimizowany.png',
    }),
  });
  render(<ImagesPage />);
  await openImage();
  expect(
    await screen.findByText(/Obraz przywrócisz na ekranie Deanonimizacja/),
  ).toBeInTheDocument();
  const exportButton = screen.getByRole('button', { name: 'Eksportuj obraz z zakrytymi danymi' });
  expect(exportButton).toBeDisabled(); // bez klucza
  fireEvent.change(screen.getByLabelText(/Klucz/), { target: { value: 'k'.repeat(16) } });
  await waitFor(() => expect(exportButton).not.toBeDisabled());
  fireEvent.click(exportButton);
  expect(
    await screen.findByText(
      /Plik do przywrócenia zaszyfrowanych obszarów: wniosek_zanonimizowany_szyfrogram\.json/,
    ),
  ).toBeInTheDocument();
  expect(
    screen.getByRole('button', { name: 'Pobierz wniosek_zanonimizowany_szyfrogram.json' }),
  ).toBeInTheDocument();
  const exp = fetchMock.mock.calls.find(([u]) => String(u).endsWith('/img1/export'));
  expect(JSON.parse(String(exp![1]!.body)).encryption_key).toBe('k'.repeat(16));
});
