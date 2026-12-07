import type { Page } from '@playwright/test';

/** Fikcyjny dokument w stanie przeglądu: jedno wykrycie PERSON („Jan Kowalski”). */
export const TEXT = 'Jan Kowalski mieszka w Warszawie przy ulicy Lipowej.';

export interface Detection {
  entity_type: string;
  start: number;
  end: number;
  score: number;
  manual?: boolean;
  excluded?: boolean;
}

export interface ReviewCall {
  action: string;
  segments: { segment_id: string; detections: Detection[] }[];
}

const SUMMARY = {
  id: 'd1',
  filename: 'pismo.docx',
  size: 1000,
  sha256: 'a'.repeat(64),
  source_path: null,
  created_at: '2026-12-01T10:00:00Z',
  updated_at: '2026-12-01T10:00:00Z',
  status: 'review',
  error: null,
  profile_id: 1,
  exports: [],
  warnings: [],
  expires_at: '2026-12-02T10:00:00Z',
};

const PROFILE = {
  id: 1,
  builtin: true,
  name: 'Domyślny',
  description: '',
  language: 'pl',
  entities: null,
  score_threshold: 0.5,
  default_operator: { type: 'replace', params: {} },
  operators: {},
  allow_list: [],
  allow_list_match: 'exact',
  deny_list: [],
  context: [],
  return_decision_process: false,
};

/**
 * Mock API backendu dla ekranu Dokumenty. Zapis przeglądu (PUT /review) zmienia stan
 * dokumentu tak jak serwer; wszystkie wywołania trafiają do `calls`.
 */
export async function mockDocumentsApi(page: Page) {
  let detections: Detection[] = [{ entity_type: 'PERSON', start: 0, end: 12, score: 0.85 }];
  const calls: ReviewCall[] = [];
  const item = () => ({
    ...SUMMARY,
    segments: [{ id: 's1', location: 'Akapit 1', text: TEXT, detections }],
    regions: [],
    manual_log: [],
  });
  const fixed: Record<string, unknown> = {
    '/api/auth/me': {
      authenticated: true,
      mode: 'station',
      login: null,
      display_name: null,
      permissions: [],
      csrf: null,
    },
    '/api/engine/status': { state: 'ready', languages: ['pl', 'en'], error: null },
    '/api/profiles': [PROFILE],
    '/api/documents/info': {
      extensions: ['.docx'],
      mode: 'station',
      retention_hours: 24,
      max_upload_mb: 100,
      ocr_available: true,
    },
    '/api/preferences/note': {
      udip: false,
      basis: 'privacy',
      person: '',
      secret_name: '',
      custom_text: '',
    },
    '/api/footnotes': [],
    '/api/preferences/masking': { style: 'labels', block_length: null },
    '/api/permissions': { permissions: [] },
  };

  await page.route('**/api/**', async (route) => {
    const request = route.request();
    const path = new URL(request.url()).pathname;
    if (path === '/api/documents/d1/review' && request.method() === 'PUT') {
      const body = request.postDataJSON() as ReviewCall;
      calls.push(body);
      for (const s of body.segments) if (s.segment_id === 's1') detections = s.detections;
      return route.fulfill({ json: item() });
    }
    if (path === '/api/documents') {
      return route.fulfill({ json: [{ ...SUMMARY, detections: detections.length }] });
    }
    if (path === '/api/documents/d1') return route.fulfill({ json: item() });
    if (path.startsWith('/api/entities')) {
      return route.fulfill({ json: ['PERSON', 'LOCATION', 'OTHER'] });
    }
    if (path in fixed) return route.fulfill({ json: fixed[path] });
    return route.fulfill({ status: 404, json: { detail: 'brak w mocku' } });
  });

  return { calls, detections: () => detections };
}

/**
 * To, co pywebview wstrzykuje do strony przy text_select=False (webview/js/customize.js).
 * Podgląd fragmentów musi pozwalać na zaznaczanie także wtedy.
 */
export async function injectPywebviewNoSelect(page: Page) {
  await page.addInitScript(() => {
    document.addEventListener('DOMContentLoaded', () => {
      const css = document.createElement('style');
      css.innerHTML =
        'body {-webkit-user-select: none; -ms-user-select: none; user-select: none; cursor: default;}';
      document.head.appendChild(css);
    });
  });
}
