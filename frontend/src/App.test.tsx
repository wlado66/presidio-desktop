import { act, fireEvent, render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import { App } from './App';
import i18n from './i18n';

beforeEach(() => {
  vi.stubGlobal(
    'fetch',
    vi.fn(
      async () =>
        new Response(JSON.stringify({ state: 'ready', languages: ['pl', 'en'], error: null })),
    ),
  );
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
  expect(screen.getByRole('heading', { name: 'Witaj w Anonimizatorze' })).toBeInTheDocument();
  for (const label of ['Tekst', 'Dokumenty', 'Obrazy', 'Dane tabelaryczne', 'Ustawienia']) {
    expect(screen.getByRole('tab', { name: label })).toBeInTheDocument();
  }
  expect(await screen.findByText('Silnik gotowy')).toBeInTheDocument();
});

test('przejście do ekranu Dokumenty', () => {
  renderApp();
  fireEvent.click(screen.getByRole('tab', { name: 'Dokumenty' }));
  expect(screen.getByRole('heading', { name: 'Dokumenty' })).toBeInTheDocument();
});

test('przełączenie na angielski', async () => {
  renderApp();
  await act(() => i18n.changeLanguage('en'));
  expect(screen.getByRole('heading', { name: 'Welcome to Anonymizer' })).toBeInTheDocument();
});

test('informacja, gdy usługa nie odpowiada', async () => {
  vi.stubGlobal(
    'fetch',
    vi.fn(async () => Promise.reject(new Error('offline'))),
  );
  renderApp();
  expect(await screen.findByText('Brak połączenia z usługą')).toBeInTheDocument();
});
