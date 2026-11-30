import { fireEvent, render, screen, waitFor } from '@testing-library/react';
import { afterEach, expect, test, vi } from 'vitest';
import '../i18n';
import { PROFILES, mockApi } from '../testUtils';
import { ProfilesPage } from './ProfilesPage';

afterEach(() => vi.unstubAllGlobals());

test('profil wbudowany jest tylko do odczytu', async () => {
  mockApi();
  render(<ProfilesPage />);
  expect(await screen.findByText(/Profil wbudowany jest tylko do odczytu/)).toBeInTheDocument();
  expect(screen.queryByRole('button', { name: 'Zapisz' })).not.toBeInTheDocument();
  expect(screen.getByLabelText(/Nazwa/)).toBeDisabled();
});

test('edycja i zapis własnego profilu', async () => {
  const fetchMock = mockApi({
    'PUT /api/profiles/2': (_u: string, init?: RequestInit) => ({
      ...JSON.parse(String(init?.body)),
      id: 2,
      builtin: false,
    }),
  });
  render(<ProfilesPage />);
  fireEvent.click(await screen.findByRole('button', { name: 'Mój profil' }));
  const name = await screen.findByLabelText(/Nazwa/);
  await waitFor(() => expect(name).toBeEnabled());
  fireEvent.change(name, { target: { value: 'Kadry' } });
  fireEvent.change(screen.getByLabelText(/Lista dozwolonych/), {
    target: { value: 'Warszawa\n\nKraków ' },
  });
  fireEvent.click(screen.getByRole('button', { name: 'Zapisz' }));
  expect(await screen.findByText('Zapisano profil')).toBeInTheDocument();
  const call = fetchMock.mock.calls.find(([, init]) => init?.method === 'PUT');
  const body = JSON.parse(String(call![1]!.body));
  expect(body.name).toBe('Kadry');
  expect(body.allow_list).toEqual(['Warszawa', 'Kraków']);
  expect(body).not.toHaveProperty('id');
});

test('kopia profilu wbudowanego tworzy nowy profil', async () => {
  const fetchMock = mockApi({
    'POST /api/profiles': (_u: string, init?: RequestInit) => ({
      ...JSON.parse(String(init?.body)),
      id: 3,
      builtin: false,
    }),
  });
  render(<ProfilesPage />);
  fireEvent.click(await screen.findByRole('button', { name: 'Utwórz kopię' }));
  expect(screen.getByLabelText(/Nazwa/)).toHaveValue(`${PROFILES[0].name} (kopia)`);
  fireEvent.click(screen.getByRole('button', { name: 'Zapisz' }));
  await screen.findByText('Zapisano profil');
  expect(fetchMock.mock.calls.some(([, init]) => init?.method === 'POST')).toBe(true);
});

test('dane szczególnej kategorii (art. 9 RODO) jako osobna grupa, domyślnie włączona', async () => {
  const fetchMock = mockApi({
    'GET /api/entities': () => ['HEALTH_DATA', 'PERSON', 'PL_PESEL', 'RELIGION'],
    'PUT /api/profiles/2': (_u: string, init?: RequestInit) => ({
      ...JSON.parse(String(init?.body)),
      id: 2,
      builtin: false,
    }),
  });
  render(<ProfilesPage />);
  fireEvent.click(await screen.findByRole('button', { name: 'Mój profil' }));
  const group = await screen.findByRole('switch', {
    name: 'Dane szczególnej kategorii (art. 9 RODO)',
  });
  await waitFor(() => expect(group).toBeEnabled());
  expect(group).toBeChecked();
  fireEvent.click(screen.getByRole('switch', { name: 'Wszystkie dostępne typy' }));
  // typy z art. 9 nie są na liście pojedynczych typów, tylko w grupie
  expect(await screen.findByRole('checkbox', { name: 'PESEL' })).toBeInTheDocument();
  expect(screen.queryByRole('checkbox', { name: 'Zdrowie (art. 9 RODO)' })).toBeNull();
  fireEvent.click(group);
  fireEvent.click(screen.getByRole('button', { name: 'Zapisz' }));
  await screen.findByText('Zapisano profil');
  const call = fetchMock.mock.calls.find(([, init]) => init?.method === 'PUT');
  const body = JSON.parse(String(call![1]!.body));
  expect(body.special_categories).toBe(false);
  expect(body.entities).toEqual(['PERSON', 'PL_PESEL']);
});
