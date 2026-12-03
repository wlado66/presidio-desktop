import { fireEvent, render, screen, waitFor } from '@testing-library/react';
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
  fireEvent.change(screen.getByLabelText('Klucz'), { target: { value: 'k'.repeat(16) } });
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

function pick(label: string, file: File) {
  fireEvent.change(screen.getByLabelText(label), { target: { files: [file] } });
}

test('obraz: przywraca zaszyfrowane obszary (obraz + szyfrogram + klucz) i daje do pobrania', async () => {
  vi.stubGlobal(
    'URL',
    Object.assign(URL, { createObjectURL: vi.fn(() => 'blob:obraz'), revokeObjectURL: vi.fn() }),
  );
  const fetchMock = mockApi({
    'GET /api/permissions': () => ({ permissions: ['deanonymize'] }),
    'POST /api/deanonymize/file': () =>
      new Response(new Blob(['png']), {
        status: 200,
        headers: {
          'Content-Type': 'image/png',
          'Content-Disposition': 'attachment; filename="wniosek_odszyfrowany.png"',
          'X-Restored-Count': '2',
        },
      }),
  });
  render(<DeanonymizePage />);
  const run = await screen.findByRole('button', { name: 'Odszyfruj plik' });
  expect(run).toBeDisabled();
  pick('Plik zanonimizowany', new File(['x'], 'wniosek_zanonimizowany.png'));
  fireEvent.change(screen.getByLabelText('Klucz użyty przy eksporcie'), {
    target: { value: 'k'.repeat(16) },
  });
  expect(run).toBeDisabled(); // obraz wymaga pliku szyfrogramu
  pick('Plik szyfrogramu (…_szyfrogram.json)', new File(['{}'], 'wniosek_szyfrogram.json'));
  expect(screen.getByText('wniosek_zanonimizowany.png')).toBeInTheDocument();
  await waitFor(() => expect(run).not.toBeDisabled());
  fireEvent.click(run);
  expect(await screen.findByText(/Przywrócono zaszyfrowane obszary: 2/)).toBeInTheDocument();
  expect(
    screen.getByRole('button', { name: 'Pobierz wniosek_odszyfrowany.png' }),
  ).toBeInTheDocument();
  const call = fetchMock.mock.calls.find(([u]) => String(u).endsWith('/deanonymize/file'));
  const form = call![1]!.body as FormData;
  expect(form.get('key')).toBe('k'.repeat(16));
  expect((form.get('file') as File).name).toBe('wniosek_zanonimizowany.png');
  expect((form.get('data') as File).name).toBe('wniosek_szyfrogram.json');
  expect(form.get('target_dir')).toBeNull();
});

test('obraz: błąd klucza z serwera jest pokazany', async () => {
  mockApi({
    'GET /api/permissions': () => ({ permissions: ['deanonymize'] }),
    'POST /api/deanonymize/file': () =>
      new Response(JSON.stringify({ detail: 'Nieprawidłowy klucz.' }), {
        status: 422,
        headers: { 'Content-Type': 'application/json' },
      }),
  });
  render(<DeanonymizePage />);
  const run = await screen.findByRole('button', { name: 'Odszyfruj plik' });
  pick('Plik zanonimizowany', new File(['x'], 'a.png'));
  pick('Plik szyfrogramu (…_szyfrogram.json)', new File(['{}'], 'a_szyfrogram.json'));
  fireEvent.change(screen.getByLabelText('Klucz użyty przy eksporcie'), {
    target: { value: 'k'.repeat(16) },
  });
  await waitFor(() => expect(run).not.toBeDisabled());
  fireEvent.click(run);
  expect(await screen.findByText(/Nieprawidłowy klucz/)).toBeInTheDocument();
});

test('DOCX: odszyfrowanie bez pliku szyfrogramu, zapis w wybranym folderze', async () => {
  const fetchMock = mockApi({
    'GET /api/permissions': () => ({ permissions: ['deanonymize'] }),
    'POST /api/deanonymize/file': () => ({
      filename: 'umowa_odszyfrowany.docx',
      saved_to: 'D:/Wyniki/umowa_odszyfrowany.docx',
      restored: 3,
    }),
  });
  const pickFolder = vi.fn(async () => 'D:/Wyniki');
  vi.stubGlobal('pywebview', { api: { pick_files: vi.fn(), pick_folder: pickFolder } });
  render(<DeanonymizePage />);
  const run = await screen.findByRole('button', { name: 'Odszyfruj plik' });
  pick('Plik zanonimizowany', new File(['x'], 'umowa_zanonimizowany.docx'));
  fireEvent.change(screen.getByLabelText('Klucz użyty przy eksporcie'), {
    target: { value: 'k'.repeat(16) },
  });
  expect(screen.getByLabelText('Plik szyfrogramu (…_szyfrogram.json)')).toBeInTheDocument();
  await waitFor(() => expect(run).not.toBeDisabled());
  fireEvent.click(run);
  expect(await screen.findByText(/Odszyfrowano wartości: 3/)).toBeInTheDocument();
  expect(screen.getByText(/D:\/Wyniki\/umowa_odszyfrowany\.docx/)).toBeInTheDocument();
  expect(pickFolder).toHaveBeenCalled();
  const call = fetchMock.mock.calls.find(([u]) => String(u).endsWith('/deanonymize/file'));
  const form = call![1]!.body as FormData;
  expect((form.get('file') as File).name).toBe('umowa_zanonimizowany.docx');
  expect(form.get('data')).toBeNull();
  expect(form.get('target_dir')).toBe('D:/Wyniki');
});
