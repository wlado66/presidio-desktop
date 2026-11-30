import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import '../i18n';
import { jsonResponse, mockApi } from '../testUtils';
import { TextPage } from './TextPage';

const TEXT = 'PESEL 44051401359, mail jan@example.com';

afterEach(() => vi.unstubAllGlobals());

function setup(overrides = {}) {
  const fetchMock = mockApi({
    'POST /api/text/analyze': () => ({
      detections: [
        {
          entity_type: 'PL_PESEL',
          start: 6,
          end: 17,
          score: 1,
          text: '44051401359',
          explanation: {
            recognizer: 'PlPeselRecognizer',
            pattern_name: 'PESEL',
            original_score: 0.4,
            score_context_improvement: 0.35,
            supportive_context_word: 'pesel',
            validation_result: true,
            textual_explanation: null,
          },
        },
        { entity_type: 'EMAIL_ADDRESS', start: 24, end: 39, score: 1, text: 'jan@example.com' },
      ],
    }),
    'POST /api/text/anonymize': (_url: string, init?: RequestInit) => {
      const body = JSON.parse(String(init?.body));
      return { text: `wynik:${body.detections.length}`, items: [] };
    },
    ...overrides,
  });
  render(<TextPage />);
  return fetchMock;
}

async function analyze() {
  fireEvent.change(screen.getByPlaceholderText('Wklej lub wpisz tekst…'), {
    target: { value: TEXT },
  });
  await waitFor(() =>
    expect(screen.getByRole('button', { name: 'Wykryj dane osobowe' })).toBeEnabled(),
  );
  fireEvent.click(screen.getByRole('button', { name: 'Wykryj dane osobowe' }));
  await screen.findByText('Lista wykryć (2)');
}

test('wykrywa, pokazuje szczegóły i anonimizuje', async () => {
  const fetchMock = setup();
  await analyze();
  expect(document.querySelector('mark[data-entity="PL_PESEL"]')).toHaveTextContent('44051401359');

  fireEvent.click(document.querySelector('mark[data-entity="PL_PESEL"]')!);
  expect(await screen.findByText('Szczegóły wykrycia')).toBeInTheDocument();
  expect(screen.getByText('PlPeselRecognizer')).toBeInTheDocument();
  expect(screen.getByText('+35%')).toBeInTheDocument();

  fireEvent.click(screen.getByRole('button', { name: 'Anonimizuj' }));
  expect(await screen.findByDisplayValue('wynik:2')).toBeInTheDocument();
  const call = fetchMock.mock.calls.find(([u]) => String(u) === '/api/text/anonymize');
  expect(JSON.parse(String(call![1]!.body)).profile_id).toBe(1);
});

test('usunięcie fałszywego trafienia przed anonimizacją', async () => {
  setup();
  await analyze();
  fireEvent.click(screen.getAllByRole('button', { name: 'Usuń wykrycie' })[1]);
  expect(screen.getByText('Lista wykryć (1)')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Anonimizuj' }));
  expect(await screen.findByDisplayValue('wynik:1')).toBeInTheDocument();
});

test('odznaczone wykrycie zostaje na liście, ale jest wysyłane jako wyłączone', async () => {
  const fetchMock = setup();
  await analyze();
  const pesel = screen.getByRole('checkbox', { name: 'Anonimizuj „44051401359”' });
  expect(pesel).toBeChecked();
  fireEvent.click(pesel);
  expect(pesel).not.toBeChecked();
  expect(screen.getByText('Lista wykryć (2)')).toBeInTheDocument();
  expect(screen.getByText('Zaznaczone do anonimizacji: 1 z 2')).toBeInTheDocument();

  fireEvent.click(screen.getByRole('button', { name: 'Anonimizuj' }));
  await screen.findByDisplayValue('wynik:2');
  const call = fetchMock.mock.calls.find(([u]) => String(u) === '/api/text/anonymize');
  const sent = JSON.parse(String(call![1]!.body)).detections;
  expect(sent.map((d: { excluded?: boolean }) => Boolean(d.excluded))).toEqual([true, false]);

  fireEvent.click(screen.getByRole('button', { name: 'Odznacz wszystkie' }));
  expect(screen.getByText('Zaznaczone do anonimizacji: 0 z 2')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Zaznacz wszystkie' }));
  expect(screen.getByText('Zaznaczone do anonimizacji: 2 z 2')).toBeInTheDocument();
});

test('zmiana tekstu po analizie blokuje anonimizację', async () => {
  setup();
  await analyze();
  fireEvent.change(screen.getByPlaceholderText('Wklej lub wpisz tekst…'), {
    target: { value: TEXT + ' nowy' },
  });
  expect(
    screen.getByText('Tekst zmienił się po analizie. Uruchom wykrywanie ponownie.'),
  ).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Anonimizuj' })).toBeDisabled();
});

test('ręczne dodanie zaznaczonego fragmentu', async () => {
  setup();
  await analyze();
  const textarea = screen.getByPlaceholderText('Wklej lub wpisz tekst…') as HTMLTextAreaElement;
  textarea.setSelectionRange(0, 5);
  fireEvent.click(screen.getByRole('button', { name: 'Dodaj' }));
  expect(screen.getByText('Lista wykryć (3)')).toBeInTheDocument();
  expect(screen.getByText('ręcznie')).toBeInTheDocument();
});

test('komunikat, gdy silnik się uruchamia', async () => {
  setup({
    'POST /api/text/analyze': () => jsonResponse({ detail: 'x' }, 503),
  });
  fireEvent.change(screen.getByPlaceholderText('Wklej lub wpisz tekst…'), {
    target: { value: TEXT },
  });
  await waitFor(() =>
    expect(screen.getByRole('button', { name: 'Wykryj dane osobowe' })).toBeEnabled(),
  );
  fireEvent.click(screen.getByRole('button', { name: 'Wykryj dane osobowe' }));
  expect(
    await screen.findByText('Silnik jeszcze się uruchamia. Spróbuj za chwilę.'),
  ).toBeInTheDocument();
});

test('menu podręczne, cofnij/ponów i dziennik ręcznych zmian (bez treści)', async () => {
  const fetchMock = setup({ 'POST /api/text/manual': () => new Response(null, { status: 204 }) });
  await analyze();
  // prawy przycisk na zaznaczonym „PESEL” → „Anonimizuj jako…” → „Inne”
  const box = screen.getByLabelText(/Podgląd z wykryciami/);
  const range = document.createRange();
  range.setStart(box.firstChild!, 0);
  range.setEnd(box.firstChild!, 5);
  window.getSelection()!.removeAllRanges();
  window.getSelection()!.addRange(range);
  fireEvent.contextMenu(box, { clientX: 5, clientY: 5 });
  fireEvent.click(await screen.findByRole('menuitem', { name: 'Anonimizuj jako…' }));
  fireEvent.click(await screen.findByRole('menuitem', { name: 'Inne' }));
  expect(await screen.findByText('Lista wykryć (3)')).toBeInTheDocument();
  expect(document.querySelector('mark[data-entity="OTHER"]')).toHaveTextContent('PESEL');

  // kliknięcie podświetlenia → „Usuń wykrycie”
  fireEvent.click(document.querySelector('mark[data-entity="EMAIL_ADDRESS"]')!);
  fireEvent.click(await screen.findByRole('menuitem', { name: 'Usuń wykrycie' }));
  expect(await screen.findByText('Lista wykryć (2)')).toBeInTheDocument();

  fireEvent.keyDown(window, { key: 'z', ctrlKey: true });
  expect(await screen.findByText('Lista wykryć (3)')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Ponów' }));
  expect(await screen.findByText('Lista wykryć (2)')).toBeInTheDocument();

  const logs = fetchMock.mock.calls
    .filter(([u]) => String(u).endsWith('/api/text/manual'))
    .map(([, i]) => JSON.parse(String(i!.body)));
  expect(logs).toEqual([
    { action: 'add', entity_types: ['OTHER'] },
    { action: 'remove', entity_types: ['EMAIL_ADDRESS'] },
    { action: 'undo', entity_types: ['EMAIL_ADDRESS'] },
    { action: 'redo', entity_types: ['EMAIL_ADDRESS'] },
  ]);
  expect(JSON.stringify(logs)).not.toContain('jan@example.com');
});
