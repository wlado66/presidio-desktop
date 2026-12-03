import { fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import type { BuiltinRecognizer, CustomRecognizer } from '../api/client';
import '../i18n';
import { mockApi } from '../testUtils';
import { RecognizersPage } from './RecognizersPage';

afterEach(() => vi.unstubAllGlobals());

const BUILTIN: BuiltinRecognizer[] = [
  {
    name: 'PlPeselRecognizer',
    entities: ['PL_PESEL'],
    languages: ['pl'],
    kind: 'pattern',
    context: ['pesel'],
    enabled: true,
  },
  {
    name: 'SpacyRecognizer',
    entities: ['PERSON', 'LOCATION'],
    languages: ['en', 'pl'],
    kind: 'ner',
    context: [],
    enabled: true,
  },
];

const CUSTOM: CustomRecognizer = {
  id: 7,
  name: 'Sygnatura sprawy',
  entity_type: 'NR_SPRAWY',
  language: 'pl',
  patterns: [{ name: 'znak', regex: '\\bSO\\.\\d{4}\\b', score: 0.4 }],
  deny_list: [],
  context: ['sprawa'],
  case_sensitive: false,
  enabled: true,
};

const list =
  (custom: CustomRecognizer[] = []) =>
  () => ({ builtin: BUILTIN, custom });

test('wyłączenie rozpoznawacza wbudowanego i wyszukiwanie', async () => {
  const fetchMock = mockApi({
    'GET /api/recognizers': list(),
    'PUT /api/recognizers/builtin/PlPeselRecognizer': () => ({ ...BUILTIN[0], enabled: false }),
  });
  render(<RecognizersPage />);
  const toggle = await screen.findByRole('switch', { name: /PlPeselRecognizer/ });
  expect(toggle).toBeChecked();
  expect(screen.getByText('Brak własnych rozpoznawaczy.')).toBeInTheDocument();
  expect(screen.getByText('model językowy')).toBeInTheDocument();
  fireEvent.click(toggle);
  await waitFor(() => expect(toggle).not.toBeChecked());
  const call = fetchMock.mock.calls.find(([, init]) => init?.method === 'PUT');
  expect(JSON.parse(String(call![1]!.body))).toEqual({ enabled: false });

  fireEvent.change(screen.getByLabelText(/Szukaj/), { target: { value: 'osoba' } });
  expect(screen.queryByText('PlPeselRecognizer')).not.toBeInTheDocument();
  expect(screen.getByText('SpacyRecognizer')).toBeInTheDocument();
});

test('nowy rozpoznawacz: test na żywo i zapis', async () => {
  const fetchMock = mockApi({
    'GET /api/recognizers': list(),
    'POST /api/recognizers/test': () => ({
      detections: [
        {
          entity_type: 'NR_SPRAWY',
          start: 12,
          end: 19,
          score: 0.75,
          text: 'SO.1234',
          explanation: {
            recognizer: 'Sygnatura sprawy',
            pattern_name: 'znak',
            original_score: 0.4,
            score_context_improvement: 0.35,
            supportive_context_word: 'sprawa',
            validation_result: null,
            textual_explanation: null,
          },
          manual: false,
          excluded: false,
        },
      ],
    }),
    'POST /api/recognizers/custom': (_u: string, init?: RequestInit) => ({
      ...JSON.parse(String(init?.body)),
      id: 7,
    }),
  });
  render(<RecognizersPage />);
  fireEvent.click(await screen.findByRole('button', { name: 'Nowy rozpoznawacz' }));
  fireEvent.change(screen.getByLabelText(/^Nazwa\s*\*?$/), {
    target: { value: 'Sygnatura sprawy' },
  });
  fireEvent.change(screen.getByLabelText(/^Typ danych/), { target: { value: 'nr_sprawy' } });
  fireEvent.change(screen.getByLabelText('Wyrażenie regularne'), {
    target: { value: '\\bSO\\.\\d{4}\\b' },
  });
  fireEvent.change(screen.getByLabelText(/^Słowa kontekstowe/), {
    target: { value: 'sprawa, znak' },
  });
  fireEvent.change(screen.getByLabelText(/^Test na żywo/), {
    target: { value: 'Znak sprawy SO.1234.' },
  });
  expect(await screen.findByText('Znalezione fragmenty: 1')).toBeInTheDocument();
  expect(screen.getByText(/„SO.1234” – pewność 75% · wzorzec: znak · kontekst: sprawa/));
  const testCall = fetchMock.mock.calls.find(([u]) => String(u).endsWith('/recognizers/test'));
  const probe = JSON.parse(String(testCall![1]!.body));
  expect(probe.text).toBe('Znak sprawy SO.1234.');
  expect(probe.recognizer.entity_type).toBe('NR_SPRAWY');
  expect(probe.recognizer.context).toEqual(['sprawa', 'znak']);

  fireEvent.click(screen.getByRole('button', { name: 'Zapisz' }));
  expect(await screen.findByText('Zapisano rozpoznawacz „Sygnatura sprawy”.')).toBeInTheDocument();
  const saveCall = fetchMock.mock.calls.find(
    ([u, init]) => String(u).endsWith('/recognizers/custom') && init?.method === 'POST',
  );
  const body = JSON.parse(String(saveCall![1]!.body));
  expect(body).toMatchObject({
    name: 'Sygnatura sprawy',
    entity_type: 'NR_SPRAWY',
    language: 'pl',
    patterns: [{ name: 'wzorzec', regex: '\\bSO\\.\\d{4}\\b', score: 0.6 }],
    context: ['sprawa', 'znak'],
    enabled: true,
  });
});

test('błąd walidacji z serwera jest czytelny', async () => {
  mockApi({
    'GET /api/recognizers': list(),
    'POST /api/recognizers/custom': () =>
      new Response(
        JSON.stringify({
          detail: [{ msg: 'Value error, Niepoprawne wyrażenie regularne: missing )' }],
        }),
        { status: 422, headers: { 'Content-Type': 'application/json' } },
      ),
  });
  render(<RecognizersPage />);
  fireEvent.click(await screen.findByRole('button', { name: 'Nowy rozpoznawacz' }));
  fireEvent.click(screen.getByRole('button', { name: 'Zapisz' }));
  expect(
    await screen.findByText('Wystąpił błąd: Niepoprawne wyrażenie regularne: missing )'),
  ).toBeInTheDocument();
});

test('lista własnych: edycja, wyłączenie i usunięcie', async () => {
  let custom = [CUSTOM];
  const fetchMock = mockApi({
    'GET /api/recognizers': () => ({ builtin: BUILTIN, custom }),
    'PUT /api/recognizers/custom/7': (_u: string, init?: RequestInit) => {
      custom = [{ ...JSON.parse(String(init?.body)), id: 7 }];
      return custom[0];
    },
    'DELETE /api/recognizers/custom/7': () => {
      custom = [];
      return new Response(null, { status: 204 });
    },
  });
  render(<RecognizersPage />);
  const table = await screen.findByRole('table', { name: 'Własne rozpoznawacze' });
  expect(within(table).getByText('wzorce: 1, słowa: 0, kontekst: 1')).toBeInTheDocument();

  fireEvent.click(within(table).getByRole('switch', { name: /Sygnatura sprawy/ }));
  await waitFor(() =>
    expect(within(table).getByRole('switch', { name: /Sygnatura sprawy/ })).not.toBeChecked(),
  );
  const put = fetchMock.mock.calls.find(([, init]) => init?.method === 'PUT');
  expect(JSON.parse(String(put![1]!.body))).toMatchObject({ enabled: false, name: CUSTOM.name });
  expect(JSON.parse(String(put![1]!.body))).not.toHaveProperty('id');

  fireEvent.click(within(table).getByRole('button', { name: 'Edytuj' }));
  expect(screen.getByLabelText('Wyrażenie regularne')).toHaveValue('\\bSO\\.\\d{4}\\b');
  expect(screen.getByLabelText(/^Słowa kontekstowe/)).toHaveValue('sprawa');

  fireEvent.click(within(table).getByRole('button', { name: /Usuń rozpoznawacz/ }));
  expect(await screen.findByText('Usunięto rozpoznawacz „Sygnatura sprawy”.')).toBeInTheDocument();
  expect(screen.getByText('Brak własnych rozpoznawaczy.')).toBeInTheDocument();
});
