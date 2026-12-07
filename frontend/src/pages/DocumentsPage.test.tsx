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

function setup(overrides: Parameters<typeof mockApi>[0] = {}) {
  return mockApi({
    'GET /api/documents/info': () => ({
      extensions: ['.docx', '.xlsx', '.txt', '.csv'],
      mode: 'station',
      retention_hours: 24,
      max_upload_mb: 100,
    }),
    'GET /api/documents': () => [SUMMARY],
    'GET /api/documents/abc': () => ITEM,
    'PUT /api/documents/abc/review': () => ITEM,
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
    ...overrides,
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
      fetchMock.mock.calls.some(([u, i]) => String(u).endsWith('/review') && i?.method === 'PUT'),
    ).toBe(true),
  );
  const put = fetchMock.mock.calls.find(([u]) => String(u).endsWith('/review'));
  expect(JSON.parse(String(put![1]!.body))).toEqual({
    action: 'remove',
    segments: [{ segment_id: 'document:1', detections: [] }],
    regions: null,
  });

  fireEvent.click(screen.getByRole('button', { name: 'Eksportuj zanonimizowany plik' }));
  expect(await screen.findByText(/Oryginał bez zmian/)).toBeInTheDocument();
  expect(screen.getByText(/W eksporcie nie zostały wykryte wartości/)).toBeInTheDocument();
});

function lastBody(fetchMock: ReturnType<typeof setup>, suffix: string, method = 'PUT') {
  const calls = fetchMock.mock.calls.filter(
    ([u, i]) => String(u).endsWith(suffix) && i?.method === method,
  );
  return calls.length ? JSON.parse(String(calls[calls.length - 1][1]!.body)) : null;
}

async function openItem() {
  fireEvent.click(await screen.findByRole('button', { name: /umowa\.docx/ }));
  return screen.findByRole('checkbox', { name: 'Anonimizuj „44051401359”' });
}

test('checkbox wykrycia jest domyślnie zaznaczony i odznaczenie zapisuje przegląd', async () => {
  const fetchMock = setup();
  render(<DocumentsPage />);
  const box = await openItem();
  expect(box).toBeChecked();
  expect(screen.getByText('Treść, akapit 2', { selector: 'td' })).toBeInTheDocument();
  expect(screen.getByText('Zaznaczone do anonimizacji: 1 z 1')).toBeInTheDocument();

  fireEvent.click(box);
  expect(box).not.toBeChecked();
  expect(screen.getByText('Zaznaczone do anonimizacji: 0 z 1')).toBeInTheDocument();
  await waitFor(() => expect(lastBody(fetchMock, '/review')).not.toBeNull());
  expect(lastBody(fetchMock, '/review')).toEqual({
    action: 'exclude',
    segments: [
      {
        segment_id: 'document:1',
        detections: [{ entity_type: 'PL_PESEL', start: 14, end: 25, score: 1, excluded: true }],
      },
    ],
    regions: null,
  });

  fireEvent.click(box);
  expect(box).toBeChecked();
  await waitFor(() => expect(lastBody(fetchMock, '/review').action).toBe('include'));
  expect(lastBody(fetchMock, '/review').segments[0].detections[0].excluded).toBe(false);
});

test('zaznacz i odznacz wszystkie, także z filtrem typu', async () => {
  const fm = setup();
  render(<DocumentsPage />);
  const box = await openItem();

  fireEvent.click(screen.getByRole('button', { name: 'Odznacz wszystkie' }));
  await waitFor(() => expect(box).not.toBeChecked());
  await waitFor(() => expect(lastBody(fm, '/review')?.action).toBe('exclude'));

  // filtr po typie: operacje dotyczą tylko wybranego typu
  fireEvent.click(screen.getByRole('combobox', { name: 'Typ danych' }));
  fireEvent.click(await screen.findByRole('option', { name: 'PESEL' }));
  fireEvent.click(screen.getByRole('button', { name: 'Zaznacz wszystkie' }));
  await waitFor(() => expect(box).toBeChecked());
  await waitFor(() => expect(lastBody(fm, '/review')?.action).toBe('include'));
});

/** Zaznacza myszą fragment [start, end) pierwszego węzła tekstu w podglądzie. */
function selectInPreview(start: number, end: number) {
  const box = screen.getAllByLabelText(/Podgląd z wykryciami/)[0];
  const range = document.createRange();
  range.setStart(box.firstChild!, start);
  range.setEnd(box.firstChild!, end);
  window.getSelection()!.removeAllRanges();
  window.getSelection()!.addRange(range);
  return box;
}

test('menu podręczne: zaznaczony fragment „Anonimizuj jako… → Osoba”', async () => {
  const fetchMock = setup();
  render(<DocumentsPage />);
  await openItem();
  fireEvent.contextMenu(selectInPreview(0, 6), { clientX: 10, clientY: 10 });
  fireEvent.click(await screen.findByRole('menuitem', { name: 'Anonimizuj jako…' }));
  fireEvent.click(await screen.findByRole('menuitem', { name: 'Osoba' }));
  await waitFor(() => expect(lastBody(fetchMock, '/review')).not.toBeNull());
  const body = lastBody(fetchMock, '/review');
  expect(body.action).toBe('add');
  expect(body.segments[0].detections).toContainEqual(
    expect.objectContaining({ entity_type: 'PERSON', start: 0, end: 6, manual: true }),
  );
  expect(await screen.findByRole('checkbox', { name: 'Anonimizuj „Klient”' })).toBeChecked();
  expect(screen.getByText('ręcznie')).toBeInTheDocument();
});

test(
  'kliknięcie wykrycia: zmień typ, popraw zakres, cofnij i ponów (także Ctrl+Z/Ctrl+Y)',
  { timeout: 20000 },
  async () => {
    const fetchMock = setup();
    render(<DocumentsPage />);
    await openItem();
    const mark = () => document.querySelector('mark')!;

    fireEvent.click(mark(), { clientX: 5, clientY: 5 });
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Zmień typ' }));
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Inne' }));
    await waitFor(() => expect(lastBody(fetchMock, '/review')?.action).toBe('change_type'));
    expect(mark().dataset.entity).toBe('OTHER');

    fireEvent.click(mark(), { clientX: 5, clientY: 5 });
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Popraw zakres' }));
    fireEvent.click(await screen.findByRole('menuitem', { name: 'Rozszerz o słowo w lewo' }));
    await waitFor(() => expect(lastBody(fetchMock, '/review')?.action).toBe('resize'));
    expect(mark().textContent).toBe('PESEL 44051401359');

    fireEvent.click(screen.getByRole('button', { name: 'Cofnij' }));
    await waitFor(() => expect(lastBody(fetchMock, '/review')?.action).toBe('undo'));
    expect(mark().textContent).toBe('44051401359');
    expect(lastBody(fetchMock, '/review').segments[0].detections[0]).toMatchObject({
      entity_type: 'OTHER',
      start: 14,
    });

    fireEvent.keyDown(window, { key: 'z', ctrlKey: true });
    await waitFor(() => expect(mark().dataset.entity).toBe('PL_PESEL'));
    fireEvent.keyDown(window, { key: 'y', ctrlKey: true });
    await waitFor(() => expect(mark().dataset.entity).toBe('OTHER'));
    expect(lastBody(fetchMock, '/review').action).toBe('redo');
  },
);

test('usuń wszystkie takie same i dodaj frazę do profilu', async () => {
  const fetchMock = setup({
    'POST /api/profiles/2/phrases': (_u, i) => ({ id: 2, ...JSON.parse(String(i?.body)) }),
    'GET /api/documents/abc': () => ({ ...ITEM, profile_id: 2 }),
  });
  render(<DocumentsPage />);
  await openItem();
  fireEvent.click(document.querySelector('mark')!, { clientX: 5, clientY: 5 });
  fireEvent.click(
    await screen.findByRole('menuitem', { name: 'Usuń wszystkie takie same w dokumencie' }),
  );
  await waitFor(() => expect(lastBody(fetchMock, '/review')?.action).toBe('remove_all'));
  expect(document.querySelector('mark')).toBeNull();

  fireEvent.click(screen.getByRole('switch', { name: 'Pokaż wszystkie fragmenty' }));
  fireEvent.contextMenu(selectInPreview(0, 6), { clientX: 10, clientY: 10 });
  fireEvent.click(await screen.findByRole('menuitem', { name: 'Zawsze ignoruj tę frazę' }));
  expect(await screen.findByText(/Dodano „Klient” do listy ignorowanych/)).toBeInTheDocument();
  expect(lastBody(fetchMock, '/phrases', 'POST')).toEqual({ list: 'allow', phrase: 'Klient' });
});

test('PDF: przeciągnięcie na stronie dodaje prostokąt, kliknięcie ramki go usuwa', async () => {
  const pdf = { ...ITEM, filename: 'skan.pdf', segments: [{ ...ITEM.segments[0], id: 'p0' }] };
  const fetchMock = setup({
    'GET /api/documents': () => [{ ...SUMMARY, filename: 'skan.pdf' }],
    'GET /api/documents/abc': () => pdf,
    'GET /api/documents/abc/pages': () => [
      {
        index: 0,
        label: 'Strona 1',
        width: 600,
        height: 800,
        segment_id: 'p0',
        words: [{ start: 14, end: 25, box: [0.1, 0.1, 0.3, 0.12] }],
      },
    ],
  });
  render(<DocumentsPage />);
  fireEvent.click(await screen.findByRole('button', { name: /skan\.pdf/ }));
  const sheet = await screen.findByTestId('page-sheet');
  expect(screen.getByRole('img', { name: 'Podgląd strony 1' })).toHaveAttribute(
    'src',
    '/api/documents/abc/pages/0/image',
  );
  // ramka wykrycia PESEL ze słów strony
  expect(screen.getByRole('button', { name: /^PESEL: Usuń ramkę/ })).toBeInTheDocument();

  sheet.getBoundingClientRect = () =>
    ({ left: 0, top: 0, width: 600, height: 800, right: 600, bottom: 800 }) as DOMRect;
  fireEvent.pointerDown(sheet, { button: 0, clientX: 60, clientY: 400, pointerId: 1 });
  fireEvent.pointerMove(sheet, { clientX: 300, clientY: 480, pointerId: 1 });
  fireEvent.pointerUp(sheet, { clientX: 300, clientY: 480, pointerId: 1 });
  await waitFor(() => expect(lastBody(fetchMock, '/review')?.action).toBe('add_area'));
  expect(lastBody(fetchMock, '/review').regions).toEqual([
    { page: 0, x0: 0.1, y0: 0.5, x1: 0.5, y1: 0.6 },
  ]);

  fireEvent.click(screen.getByRole('button', { name: 'Usuń zaznaczony obszar' }));
  fireEvent.click(await screen.findByRole('menuitem', { name: 'Usuń zaznaczony obszar' }));
  await waitFor(() => expect(lastBody(fetchMock, '/review')?.action).toBe('remove_area'));
  expect(lastBody(fetchMock, '/review').regions).toEqual([]);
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

test('sposób anonimizacji: wybór czarnego zacienienia jest zapamiętany i wysłany w eksporcie', async () => {
  const fetchMock = setup({
    'GET /api/preferences/masking': () => ({ style: 'labels', block_length: null }),
    'PUT /api/preferences/masking': (_u, i) => JSON.parse(String(i?.body)),
  });
  render(<DocumentsPage />);
  fireEvent.click(await screen.findByRole('button', { name: /umowa\.docx/ }));
  const labels = await screen.findByRole('radio', { name: /Etykiety/ });
  await waitFor(() => expect(labels).toBeChecked());
  fireEvent.click(screen.getByRole('radio', { name: /Czarne zacienienie/ }));
  expect(await screen.findByText(/znakami █ na czarnym tle/)).toBeInTheDocument();
  await waitFor(() =>
    expect(lastBody(fetchMock, '/api/preferences/masking')).toEqual({
      style: 'blackout',
      block_length: null,
    }),
  );
  fireEvent.click(screen.getByRole('button', { name: 'Eksportuj zanonimizowany plik' }));
  await waitFor(() =>
    expect(lastBody(fetchMock, '/export', 'POST')?.masking.style).toBe('blackout'),
  );
});
