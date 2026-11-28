import { vi } from 'vitest';
import type { Profile } from './api/client';
import { emptyProfile } from './api/client';

export const PROFILES: Profile[] = [
  { ...emptyProfile('Pełna anonimizacja'), id: 1, builtin: true },
  { ...emptyProfile('Mój profil'), id: 2, builtin: false },
];

type Handler = (url: string, init?: RequestInit) => unknown;

export function jsonResponse(body: unknown, status = 200): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: { 'Content-Type': 'application/json' },
  });
}

/** Atrapa backendu: domyślne odpowiedzi + nadpisania dla wybranych ścieżek. */
export function mockApi(overrides: Record<string, Handler> = {}) {
  const defaults: Record<string, Handler> = {
    'GET /api/engine/status': () => ({ state: 'ready', languages: ['pl', 'en'], error: null }),
    'GET /api/profiles': () => PROFILES,
    'GET /api/auth/me': () => ({
      authenticated: true,
      mode: 'station',
      login: 'local',
      display_name: 'Użytkownik',
      permissions: ['admin', 'anonymize', 'deanonymize'],
      csrf: null,
    }),
    'GET /api/entities': () => ['EMAIL_ADDRESS', 'PERSON', 'PL_NIP', 'PL_PESEL'],
  };
  const handlers = { ...defaults, ...overrides };
  const fetchMock = vi.fn(async (input: RequestInfo | URL, init?: RequestInit) => {
    const url = String(input);
    const key = `${init?.method ?? 'GET'} ${url.split('?')[0]}`;
    const handler = handlers[key];
    if (!handler) return jsonResponse({ detail: `brak atrapy: ${key}` }, 404);
    const body = handler(url, init);
    return body instanceof Response ? body : jsonResponse(body);
  });
  vi.stubGlobal('fetch', fetchMock);
  return fetchMock;
}
