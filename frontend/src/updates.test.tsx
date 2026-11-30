import { act, fireEvent, render, screen, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { afterEach, beforeEach, expect, test, vi } from 'vitest';
import type { UpdateStatus } from './api/client';
import { App } from './App';
import i18n from './i18n';
import { jsonResponse, mockApi } from './testUtils';

const RELEASE = {
  version: '9.9.9',
  notes: '## Zmiany\n- Szybsze OCR',
  published_at: '2026-12-01T10:00:00Z',
  page_url: 'https://github.com/wlado66/presidio-desktop/releases/tag/v9.9.9',
  installer_name: 'Anonimizator-9.9.9-instalator.exe',
  installer_size: 100 * 1024 * 1024,
};

function status(over: Partial<UpdateStatus> = {}): UpdateStatus {
  return {
    current_version: '0.1.0',
    enabled: true,
    policy_disabled: false,
    status: 'available',
    release: RELEASE,
    downloaded: 0,
    total: 0,
    error: null,
    installer_path: null,
    checked_at: null,
    last_check_failed: false,
    ...over,
  };
}

function renderApp(path = '/') {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <App />
    </MemoryRouter>,
  );
}

beforeEach(() => {
  try {
    sessionStorage.clear();
  } catch {
    // brak pamięci sesji
  }
});

afterEach(async () => {
  vi.unstubAllGlobals();
  delete window.pywebview;
  await act(() => i18n.changeLanguage('pl'));
});

test('komunikat o aktualizacji z listą zmian i przycisk „Później”', async () => {
  mockApi({ 'GET /api/updates': () => status() });
  renderApp();
  expect(await screen.findByText('Dostępna aktualizacja 9.9.9')).toBeInTheDocument();
  expect(screen.getByText(/Szybsze OCR/)).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Później' }));
  expect(screen.queryByText('Dostępna aktualizacja 9.9.9')).not.toBeInTheDocument();
});

test('pobieranie z postępem, potem instrukcja SmartScreen i instalacja po zamknięciu', async () => {
  let current = status();
  const fetchMock = mockApi({
    'GET /api/updates': () => current,
    'POST /api/updates/download': () => {
      current = status({
        status: 'downloading',
        downloaded: 50 * 1024 * 1024,
        total: RELEASE.installer_size,
      });
      return current;
    },
  });
  const install = vi.fn(async () => true);
  window.pywebview = {
    api: { pick_files: async () => [], pick_folder: async () => null, install_update: install },
  };
  renderApp();
  fireEvent.click(await screen.findByRole('button', { name: 'Pobierz i zainstaluj' }));
  expect(await screen.findByText('50.0 MB z 100.0 MB')).toBeInTheDocument();
  current = status({ status: 'ready', installer_path: 'C:\\dane\\aktualizacje\\x.exe' });
  fireEvent.click(await screen.findByRole('button', { name: 'Zainstaluj…' }, { timeout: 3000 }));
  expect(screen.getByText('Kliknij „Więcej informacji”.')).toBeInTheDocument();
  expect(screen.getByText('Kliknij „Uruchom mimo to”.')).toBeInTheDocument();
  fireEvent.click(screen.getByRole('button', { name: 'Zamknij aplikację i zainstaluj' }));
  await waitFor(() => expect(install).toHaveBeenCalled());
  expect(fetchMock.mock.calls.some(([u]) => String(u).includes('github'))).toBe(false);
});

test('błąd sumy kontrolnej jest pokazany z możliwością ponowienia', async () => {
  mockApi({
    'GET /api/updates': () =>
      status({
        status: 'error',
        error: 'Suma kontrolna SHA-256 pobranego instalatora nie zgadza się.',
      }),
  });
  renderApp();
  expect(await screen.findByText(/Suma kontrolna SHA-256/)).toBeInTheDocument();
  expect(screen.getByRole('button', { name: 'Spróbuj ponownie' })).toBeInTheDocument();
});

test('bez uprawnień administratora (403) nie ma komunikatu', async () => {
  mockApi({
    'GET /api/auth/me': () => ({
      authenticated: true,
      mode: 'server',
      login: 'jan.kowalski',
      display_name: 'Jan Kowalski',
      permissions: ['anonymize'],
      csrf: 'tok',
    }),
    'GET /api/updates': () => jsonResponse({ detail: 'tylko admin' }, 403),
  });
  renderApp();
  expect(await screen.findByText('Jan Kowalski')).toBeInTheDocument();
  expect(screen.queryByText(/Dostępna aktualizacja/)).not.toBeInTheDocument();
});

test('Ustawienia: przełącznik i ręczne sprawdzenie bez internetu', async () => {
  let enabled = true;
  const fetchMock = mockApi({
    'GET /api/updates': () => status({ status: 'up_to_date', release: null, enabled }),
    'POST /api/updates/check': () =>
      status({ status: 'idle', release: null, last_check_failed: true, enabled }),
    'PUT /api/updates/settings': (_u, init) => {
      enabled = JSON.parse(String(init?.body)).enabled;
      return status({ status: enabled ? 'idle' : 'disabled', release: null, enabled });
    },
  });
  renderApp('/ustawienia');
  fireEvent.click(await screen.findByRole('button', { name: 'Sprawdź aktualizacje' }));
  expect(await screen.findByText(/Nie udało się sprawdzić aktualizacji/)).toBeInTheDocument();
  const toggle = screen.getByRole('switch', { name: 'Sprawdzaj aktualizacje' });
  expect(toggle).toBeChecked();
  fireEvent.click(toggle);
  await waitFor(() => expect(enabled).toBe(false));
  const put = fetchMock.mock.calls.find(
    ([u, i]) => String(u).endsWith('/settings') && i?.method === 'PUT',
  );
  expect(JSON.parse(String(put![1]!.body))).toEqual({ enabled: false });
});

test('Ustawienia: wyłączone przez administratora w instalacji', async () => {
  mockApi({
    'GET /api/updates': () =>
      status({ status: 'disabled', release: null, enabled: false, policy_disabled: true }),
  });
  renderApp('/ustawienia');
  const toggle = await screen.findByRole('switch', { name: 'Sprawdzaj aktualizacje' });
  expect(toggle).toBeDisabled();
  expect(screen.getByText(/wyłączył administrator/)).toBeInTheDocument();
});
