import { act, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { App } from './App';
import { SESSION_CHECK_TIMEOUT_MS } from './api/client';
import i18n from './i18n';
import { jsonResponse, mockApi } from './testUtils';

beforeEach(() => {
  mockApi();
});

afterEach(async () => {
  vi.unstubAllGlobals();
  await act(() => i18n.changeLanguage('pl'));
});

function renderApp(path = '/') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

test('domyślnie interfejs jest po polsku i pokazuje wszystkie ekrany', async () => {
  renderApp();
  expect(
    await screen.findByRole('heading', { name: 'Witaj w Anonimizatorze' }),
  ).toBeInTheDocument();
  for (const label of ['Tekst', 'Dokumenty', 'Obrazy', 'Dane tabelaryczne', 'Ustawienia']) {
    expect(screen.getByRole('tab', { name: label })).toBeInTheDocument();
  }
  expect(await screen.findByText('Silnik gotowy')).toBeInTheDocument();
});

test('przejście do ekranu Dokumenty', async () => {
  renderApp();
  fireEvent.click(await screen.findByRole('tab', { name: 'Dokumenty' }));
  expect(screen.getByRole('heading', { name: 'Dokumenty' })).toBeInTheDocument();
});

test('przełączenie na angielski', async () => {
  renderApp();
  await screen.findByRole('tab', { name: 'Dokumenty' });
  await act(() => i18n.changeLanguage('en'));
  expect(screen.getByRole('heading', { name: 'Welcome to Anonymizer' })).toBeInTheDocument();
});

test('błąd połączenia przy starcie: komunikat z instrukcją i ponowienie', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => Promise.reject(new Error('offline'))),
  );
  renderApp();
  expect(
    await screen.findByRole('heading', { name: 'Aplikacja nie odpowiada' }),
  ).toBeInTheDocument();
  expect(screen.getByText(/anonimizator\.log/)).toBeInTheDocument();
  mockApi();
  fireEvent.click(screen.getByRole('button', { name: 'Spróbuj ponownie' }));
  expect(
    await screen.findByRole('heading', { name: 'Witaj w Anonimizatorze' }),
  ).toBeInTheDocument();
});

test('sprawdzanie sesji nie czeka bez końca, gdy usługa milczy', async () => {
  vi.useFakeTimers();
  try {
    // Odpowiedź nigdy nie przychodzi; kończy ją dopiero przerwanie żądania.
    vi.stubGlobal(
      'fetch',
      vi.fn(
        (_input: RequestInfo | URL, init?: RequestInit) =>
          new Promise((_resolve, reject) => {
            init?.signal?.addEventListener('abort', () =>
              reject(new DOMException('przerwano', 'AbortError')),
            );
          }),
      ),
    );
    renderApp();
    expect(screen.getByText('Sprawdzanie sesji…')).toBeInTheDocument();
    await act(() => vi.advanceTimersByTimeAsync(SESSION_CHECK_TIMEOUT_MS + 100));
    expect(screen.getByRole('heading', { name: 'Aplikacja nie odpowiada' })).toBeInTheDocument();
  } finally {
    vi.useRealTimers();
  }
});

const SERVER_ME = {
  authenticated: true,
  mode: 'server',
  login: 'jan.kowalski',
  display_name: 'Jan Kowalski',
  permissions: ['anonymize'],
  csrf: 'tok123',
};

test('tryb serwerowy: logowanie, nazwa użytkownika, CSRF i ukryty dziennik', async () => {
  let loggedIn = false;
  const fetchMock = mockApi({
    'GET /api/auth/me': () =>
      loggedIn ? SERVER_ME : { ...SERVER_ME, authenticated: false, csrf: null, login: null },
    'POST /api/auth/login': (_u, init) => {
      const body = JSON.parse(String(init?.body));
      if (body.password !== 'dobre')
        return jsonResponse({ detail: 'Nieprawidłowy login lub hasło.' }, 401);
      loggedIn = true;
      return SERVER_ME;
    },
    'POST /api/auth/logout': () => new Response(null, { status: 204 }),
  });
  renderApp();
  const login = await screen.findByRole('textbox', { name: /Login/ });
  fireEvent.change(login, { target: { value: 'jan.kowalski' } });
  fireEvent.change(screen.getByLabelText(/Hasło/), { target: { value: 'zle' } });
  fireEvent.click(screen.getByRole('button', { name: 'Zaloguj' }));
  expect(await screen.findByText('Nieprawidłowy login lub hasło.')).toBeInTheDocument();

  fireEvent.change(screen.getByLabelText(/Hasło/), { target: { value: 'dobre' } });
  fireEvent.click(screen.getByRole('button', { name: 'Zaloguj' }));
  expect(await screen.findByText('Jan Kowalski')).toBeInTheDocument();
  expect(screen.queryByRole('tab', { name: 'Dziennik i statystyki' })).not.toBeInTheDocument();

  fireEvent.click(screen.getByRole('button', { name: 'Wyloguj' }));
  expect(await screen.findByRole('button', { name: 'Zaloguj' })).toBeInTheDocument();
  const logout = fetchMock.mock.calls.find(([u]) => String(u).endsWith('/logout'));
  expect(new Headers(logout![1]!.headers).get('X-CSRF-Token')).toBe('tok123');
});
