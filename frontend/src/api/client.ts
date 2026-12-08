export type EngineState = 'not_started' | 'loading' | 'ready' | 'error';

export interface EngineStatus {
  state: EngineState;
  languages: string[];
  error: string | null;
}

export type OperatorType = 'replace' | 'redact' | 'mask' | 'hash' | 'encrypt' | 'keep';
export const OPERATOR_TYPES: OperatorType[] = [
  'replace',
  'redact',
  'mask',
  'hash',
  'encrypt',
  'keep',
];

export interface OperatorConfig {
  type: OperatorType;
  params: Record<string, string | number | boolean>;
}

export interface ProfileData {
  name: string;
  description: string;
  language: 'pl' | 'en';
  entities: string[] | null;
  /** Dane szczególnej kategorii (art. 9 RODO) jako osobna grupa; brak = włączona. */
  special_categories?: boolean;
  score_threshold: number;
  default_operator: OperatorConfig;
  operators: Record<string, OperatorConfig>;
  allow_list: string[];
  allow_list_match: 'exact' | 'regex';
  deny_list: string[];
  context: string[];
  return_decision_process: boolean;
}

export interface Profile extends ProfileData {
  id: number;
  builtin: boolean;
}

export interface Explanation {
  recognizer: string;
  pattern_name: string | null;
  original_score: number;
  score_context_improvement: number;
  supportive_context_word: string;
  validation_result: boolean | null;
  textual_explanation: string | null;
}

export interface Detection {
  entity_type: string;
  start: number;
  end: number;
  score: number;
  text?: string | null;
  explanation?: Explanation | null;
  manual?: boolean;
  /** Odznaczone w przeglądzie: zostaje na liście, ale nie jest anonimizowane. */
  excluded?: boolean;
}

export interface AnonymizedItem {
  entity_type: string;
  start: number;
  end: number;
  operator: string;
  text: string;
}

export interface AnonymizeResult {
  text: string;
  items: AnonymizedItem[];
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message);
  }
}

let csrfToken: string | null = null;

/** Token CSRF sesji (tryb serwerowy); dołączany do żądań zmieniających dane. */
export function setCsrfToken(token: string | null) {
  csrfToken = token;
}

export const UNAUTHORIZED_EVENT = 'anonimizator:unauthorized';

async function apiError(resp: Response): Promise<ApiError> {
  let message = `HTTP ${resp.status}`;
  try {
    const body = (await resp.json()) as { detail?: unknown };
    if (typeof body.detail === 'string') message = body.detail;
    else if (Array.isArray(body.detail)) {
      // błędy walidacji FastAPI/Pydantic: [{ msg: 'Value error, …' }, …]
      const msgs = (body.detail as { msg?: unknown }[])
        .map((d) => (typeof d.msg === 'string' ? d.msg.replace(/^Value error, /, '') : ''))
        .filter(Boolean);
      if (msgs.length) message = msgs.join(' ');
    }
  } catch {
    // brak treści JSON
  }
  return new ApiError(resp.status, message);
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const method = (init?.method ?? 'GET').toUpperCase();
  const headers = new Headers(init?.headers);
  if (csrfToken && method !== 'GET' && method !== 'HEAD') headers.set('X-CSRF-Token', csrfToken);
  const resp = await fetch(path, { credentials: 'same-origin', ...init, headers });
  if (resp.status === 401 && !path.startsWith('/api/auth/')) {
    window.dispatchEvent(new Event(UNAUTHORIZED_EVENT));
  }
  if (!resp.ok) throw await apiError(resp);
  if (resp.status === 204) return undefined as T;
  const type = resp.headers.get('content-type') ?? '';
  return (type.includes('json') ? await resp.json() : await resp.text()) as T;
}

const json = (method: string, body: unknown): RequestInit => ({
  method,
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify(body),
});

export const api = {
  engineStatus: () => request<EngineStatus>('/api/engine/status'),
  engineStart: () => request<EngineStatus>('/api/engine/start', { method: 'POST' }),
  entities: (language: string) => request<string[]>(`/api/entities?language=${language}`),
  profiles: () => request<Profile[]>('/api/profiles'),
  createProfile: (data: ProfileData) => request<Profile>('/api/profiles', json('POST', data)),
  updateProfile: (id: number, data: ProfileData) =>
    request<Profile>(`/api/profiles/${id}`, json('PUT', data)),
  deleteProfile: (id: number) => request<void>(`/api/profiles/${id}`, { method: 'DELETE' }),
  /** „Dodaj do profilu” z menu podręcznego: allow = ignoruj, deny = zawsze anonimizuj. */
  addPhrase: (id: number, list: 'allow' | 'deny', phrase: string) =>
    request<Profile>(`/api/profiles/${id}/phrases`, json('POST', { list, phrase })),
  /** Dziennik ręcznych zmian na ekranie Tekst (bez treści, tylko typy). */
  logManual: (action: ManualAction, entityTypes: string[]) =>
    request<void>('/api/text/manual', json('POST', { action, entity_types: entityTypes })),
  exportProfile: (id: number) => request<string>(`/api/profiles/${id}/export`),
  importProfile: (yaml: string) =>
    request<Profile>('/api/profiles/import', {
      method: 'POST',
      headers: { 'Content-Type': 'text/plain' },
      body: yaml,
    }),
  analyze: (text: string, profileId: number) =>
    request<{ detections: Detection[] }>(
      '/api/text/analyze',
      json('POST', { text, profile_id: profileId }),
    ),
  anonymize: (text: string, profileId: number, detections: Detection[], encryptionKey?: string) =>
    request<AnonymizeResult>(
      '/api/text/anonymize',
      json('POST', {
        text,
        profile_id: profileId,
        detections,
        encryption_key: encryptionKey || null,
      }),
    ),
};

export function emptyProfile(name: string): ProfileData {
  return {
    name,
    description: '',
    language: 'pl',
    entities: null,
    special_categories: true,
    score_threshold: 0.35,
    default_operator: { type: 'replace', params: {} },
    operators: {},
    allow_list: [],
    allow_list_match: 'exact',
    deny_list: [],
    context: [],
    return_decision_process: true,
  };
}

export function usesEncryption(p: ProfileData): boolean {
  return (
    p.default_operator.type === 'encrypt' ||
    Object.values(p.operators).some((o) => o.type === 'encrypt')
  );
}

// --- Dokumenty, zadania, wsadowo ------------------------------------------------------

export type ItemStatus = 'new' | 'analyzing' | 'review' | 'error';

export interface ExportInfo {
  filename: string;
  created_at: string;
  saved_to: string | null;
  original_unchanged: boolean;
  leaked_values: number;
  note_added: boolean;
  note_file: string | null;
  note_values: number;
  /** Obraz: plik szyfrogramu obszarów do przywrócenia kluczem (Deanonimizacja). */
  key_file?: string | null;
  /** Sposób anonimizacji: etykiety albo czarne zacienienie. */
  style?: ExportStyle;
}

export interface WorkItemSummary {
  id: string;
  filename: string;
  size: number;
  sha256: string;
  source_path: string | null;
  created_at: string;
  updated_at: string;
  status: ItemStatus;
  error: string | null;
  profile_id: number | null;
  detections: number;
  exports: ExportInfo[];
  warnings: string[];
  expires_at: string;
}

export interface SegmentState {
  id: string;
  location: string;
  text: string;
  detections: Detection[];
}

/** Ręcznie zaznaczony prostokąt do zaczernienia (PDF, obrazy); współrzędne 0–1 strony. */
export interface Region {
  page: number;
  x0: number;
  y0: number;
  x1: number;
  y1: number;
  entity_type?: string;
}

/** Rodzaj ręcznej zmiany w przeglądzie (dziennik: kto, co, kiedy – bez wartości). */
export type ManualAction =
  | 'add'
  | 'add_all'
  | 'remove'
  | 'remove_all'
  | 'change_type'
  | 'resize'
  | 'include'
  | 'exclude'
  | 'add_area'
  | 'remove_area'
  | 'undo'
  | 'redo'
  | 'profile_phrase';

export interface ManualChange {
  at: string;
  user: string;
  action: ManualAction;
  counts: Record<string, number>;
}

export interface WorkItem extends Omit<WorkItemSummary, 'detections' | 'expires_at'> {
  segments: SegmentState[];
  regions?: Region[];
  manual_log?: ManualChange[];
}

/** Strona PDF lub klatka obrazu: słowa z ramkami (ułamki strony) do podglądu wykryć. */
export interface PageInfo {
  index: number;
  label: string;
  width: number;
  height: number;
  segment_id: string | null;
  words: { start: number; end: number; box: [number, number, number, number] }[];
}

export interface Job {
  id: string;
  kind: string;
  status: 'queued' | 'running' | 'done' | 'error';
  ref: string | null;
  progress: number;
  total: number;
  message: string | null;
  result: Record<string, unknown> | null;
}

export interface BatchRow {
  plik: string;
  status: string;
  kod: 'ok' | 'check' | 'error';
  wykrycia: number;
  typy: string;
  eksport: string;
  oryginał_bez_zmian: string;
  pozostałe_wartości: number | string;
  uwagi: string;
}

export type NoteBasis = 'privacy' | 'business' | 'statutory';

/** Sposób anonimizacji przy eksporcie: etykiety (operatory profilu) albo czarne zacienienie. */
export type ExportStyle = 'labels' | 'blackout';

export interface MaskingOptions {
  style: ExportStyle;
  /** null: tyle znaków maski, ile miał oryginał; liczba: zawsze tyle znaków. */
  block_length: number | null;
}

export const DEFAULT_MASKING: MaskingOptions = { style: 'labels', block_length: null };
export const MAX_BLOCK_LENGTH = 50;

export const maskingApi = {
  preferences: () => request<MaskingOptions>('/api/preferences/masking'),
  savePreferences: (m: MaskingOptions) =>
    request<MaskingOptions>('/api/preferences/masking', json('PUT', m)),
};

/** Przypis o wyłączeniu jawności (art. 8 ust. 5 UDIP) i przypis własny. */
export interface NoteOptions {
  udip: boolean;
  basis: NoteBasis;
  person: string;
  secret_name: string;
  custom_text: string;
}

export const EMPTY_NOTE: NoteOptions = {
  udip: false,
  basis: 'privacy',
  person: '',
  secret_name: '',
  custom_text: '',
};

export interface SavedFootnote {
  id: number;
  name: string;
  text: string;
}

export const notesApi = {
  preferences: () => request<NoteOptions>('/api/preferences/note'),
  savePreferences: (n: NoteOptions) =>
    request<NoteOptions>('/api/preferences/note', json('PUT', n)),
  preview: (n: NoteOptions) => request<{ lines: string[] }>('/api/notes/preview', json('POST', n)),
  footnotes: () => request<SavedFootnote[]>('/api/footnotes'),
  createFootnote: (name: string, text: string) =>
    request<SavedFootnote>('/api/footnotes', json('POST', { name, text })),
  deleteFootnote: (id: number) => request<void>(`/api/footnotes/${id}`, { method: 'DELETE' }),
};

export interface DocumentsInfo {
  extensions: string[];
  mode: 'station' | 'server';
  retention_hours: number;
  max_upload_mb: number;
  ocr_available: boolean;
}

export const documentsApi = {
  info: () => request<DocumentsInfo>('/api/documents/info'),
  list: () => request<WorkItemSummary[]>('/api/documents'),
  upload: (files: File[]) => {
    const form = new FormData();
    files.forEach((f) => form.append('files', f));
    return request<WorkItemSummary[]>('/api/documents/upload', { method: 'POST', body: form });
  },
  openPath: (path: string) =>
    request<WorkItemSummary>('/api/documents/open-path', json('POST', { path })),
  get: (id: string) => request<WorkItem>(`/api/documents/${id}`),
  remove: (id: string) => request<void>(`/api/documents/${id}`, { method: 'DELETE' }),
  analyze: (id: string, profileId: number) =>
    request<Job>(`/api/documents/${id}/analyze`, json('POST', { profile_id: profileId })),
  setDetections: (id: string, segmentId: string, detections: Detection[]) =>
    request<WorkItemSummary>(
      `/api/documents/${id}/detections`,
      json('PUT', { segment_id: segmentId, detections }),
    ),
  /** Zaznacza/odznacza naraz wszystkie wykrycia (opcjonalnie tylko podanych typów). */
  review: (
    id: string,
    action: ManualAction,
    segments: { segment_id: string; detections: Detection[] }[],
    regions?: Region[] | null,
  ) =>
    request<WorkItem>(
      `/api/documents/${id}/review`,
      json('PUT', { action, segments, regions: regions ?? null }),
    ),
  pages: (id: string) => request<PageInfo[]>(`/api/documents/${id}/pages`),
  pageImageUrl: (id: string, index: number) => `/api/documents/${id}/pages/${index}/image`,
  /** Podgląd wyniku (obrazy): zaznaczone wykrycia i prostokąty zamalowane, bez eksportu. */
  pagePreviewUrl: (id: string, index: number, version: number) =>
    `/api/documents/${id}/pages/${index}/preview?v=${version}`,
  setSelection: (id: string, included: boolean, entityTypes: string[] | null = null) =>
    request<WorkItem>(
      `/api/documents/${id}/selection`,
      json('PUT', { included, entity_types: entityTypes }),
    ),
  export: (
    id: string,
    opts: {
      encryptionKey?: string;
      targetDir?: string;
      note?: NoteOptions | null;
      masking?: MaskingOptions;
    },
  ) =>
    request<{ export: ExportInfo; download_url: string }>(
      `/api/documents/${id}/export`,
      json('POST', {
        encryption_key: opts.encryptionKey || null,
        target_dir: opts.targetDir ?? null,
        note: opts.note ?? null,
        masking: opts.masking ?? DEFAULT_MASKING,
      }),
    ),
  job: (id: string) => request<Job>(`/api/jobs/${id}`),
  batch: (body: {
    profile_id: number;
    item_ids?: string[];
    source_dir?: string | null;
    target_dir?: string | null;
    encryption_key?: string | null;
    note?: NoteOptions | null;
    masking?: MaskingOptions;
  }) => request<Job>('/api/batch', json('POST', body)),
};

/** Czeka na zakończenie zadania, wywołując onProgress przy każdej zmianie. */
export async function waitForJob(
  id: string,
  onProgress: (job: Job) => void,
  intervalMs = 500,
): Promise<Job> {
  for (;;) {
    const job = await documentsApi.job(id);
    onProgress(job);
    if (job.status === 'done' || job.status === 'error') return job;
    await new Promise((r) => setTimeout(r, intervalMs));
  }
}

export function triggerDownload(url: string, filename = '') {
  const a = document.createElement('a');
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
}

// --- Dane tabelaryczne -------------------------------------------------------------
export interface ColumnInfo {
  index: number;
  name: string;
  entity: string | null;
  source: 'values' | 'header' | null;
  share: number;
  filled: number;
}

export interface TableInfo {
  index: number;
  sheet: string;
  rows: number;
  columns: ColumnInfo[];
  preview: string[][];
}

export interface ColumnRule {
  table: number;
  column: number;
  entity: string;
  operator: OperatorConfig;
}

/** Fragment zaznaczony ręcznie w podglądzie tabeli, anonimizowany w każdej komórce. */
export interface PhraseRule {
  text: string;
  entity: string;
  operator?: OperatorConfig;
}

export interface TablesState {
  profile_id: number | null;
  tables: TableInfo[];
  rules: ColumnRule[];
  phrases?: PhraseRule[];
}

export interface TablesView {
  item_id: string;
  filename: string;
  state: TablesState | null;
}

export const TABLE_EXTENSIONS = ['.csv', '.xlsx'];

export const tablesApi = {
  get: (id: string) => request<TablesView>(`/api/tables/${id}`),
  analyze: (id: string, profileId: number) =>
    request<Job>(`/api/tables/${id}/analyze`, json('POST', { profile_id: profileId })),
  saveRules: (id: string, rules: ColumnRule[]) =>
    request<TablesView>(`/api/tables/${id}/rules`, json('PUT', { rules })),
  savePhrases: (id: string, action: ManualAction, phrases: PhraseRule[]) =>
    request<TablesView>(`/api/tables/${id}/phrases`, json('PUT', { action, phrases })),
  preview: (id: string, rules: ColumnRule[], encryptionKey?: string, phrases: PhraseRule[] = []) =>
    request<{ tables: { index: number; rows: string[][] }[] }>(
      `/api/tables/${id}/preview`,
      json('POST', { rules, phrases, encryption_key: encryptionKey || null }),
    ),
  export: (
    id: string,
    rules: ColumnRule[],
    opts: {
      encryptionKey?: string;
      targetDir?: string;
      note?: NoteOptions | null;
      phrases?: PhraseRule[];
    },
  ) =>
    request<{ export: ExportInfo; download_url: string }>(
      `/api/tables/${id}/export`,
      json('POST', {
        rules,
        phrases: opts.phrases ?? null,
        encryption_key: opts.encryptionKey || null,
        target_dir: opts.targetDir ?? null,
        note: opts.note ?? null,
      }),
    ),
};

// --- Rozpoznawacze -------------------------------------------------------------------
export interface BuiltinRecognizer {
  name: string;
  entities: string[];
  languages: string[];
  kind: 'pattern' | 'ner' | 'other';
  context: string[];
  enabled: boolean;
}

export interface RecognizerPattern {
  name: string;
  regex: string;
  score: number;
}

export interface CustomRecognizerData {
  name: string;
  entity_type: string;
  language: 'pl' | 'en';
  patterns: RecognizerPattern[];
  deny_list: string[];
  context: string[];
  case_sensitive: boolean;
  enabled: boolean;
}

export interface CustomRecognizer extends CustomRecognizerData {
  id: number;
}

export const emptyRecognizer = (): CustomRecognizerData => ({
  name: '',
  entity_type: '',
  language: 'pl',
  patterns: [{ name: 'wzorzec', regex: '', score: 0.6 }],
  deny_list: [],
  context: [],
  case_sensitive: false,
  enabled: true,
});

export const recognizersApi = {
  list: () =>
    request<{ builtin: BuiltinRecognizer[]; custom: CustomRecognizer[] }>('/api/recognizers'),
  setBuiltin: (name: string, enabled: boolean) =>
    request<BuiltinRecognizer>(
      `/api/recognizers/builtin/${encodeURIComponent(name)}`,
      json('PUT', { enabled }),
    ),
  create: (data: CustomRecognizerData) =>
    request<CustomRecognizer>('/api/recognizers/custom', json('POST', data)),
  update: (id: number, data: CustomRecognizerData) =>
    request<CustomRecognizer>(`/api/recognizers/custom/${id}`, json('PUT', data)),
  remove: (id: number) => request<void>(`/api/recognizers/custom/${id}`, { method: 'DELETE' }),
  /** Test definicji na przykładowym tekście (bez zapisu). */
  test: (recognizer: CustomRecognizerData, text: string, signal?: AbortSignal) =>
    request<{ detections: Detection[] }>('/api/recognizers/test', {
      ...json('POST', { recognizer, text }),
      signal,
    }),
};

// --- Deanonimizacja ----------------------------------------------------------------
export interface DeanonymizeResult {
  text: string;
  items: { start: number; end: number; text: string }[];
  candidates: number;
  failed: number;
}

export interface RestoredFile {
  filename: string;
  /** Pełna ścieżka zapisu (tryb stanowiskowy) albo null, gdy plik jest do pobrania. */
  saved_to: string | null;
  restored: number;
  /** Adres pliku do pobrania (blob) w przeglądarce. */
  url: string | null;
}

export const deanonymizeApi = {
  permissions: () => request<{ permissions: string[] }>('/api/permissions'),
  run: (text: string, key: string) =>
    request<DeanonymizeResult>('/api/deanonymize', json('POST', { text, key })),
  /**
   * Odszyfrowuje plik eksportu: DOCX/XLSX/TXT/CSV na miejscu, PDF i obrazy z plikiem
   * szyfrogramu (`data`).
   */
  restoreFile: async (
    file: File,
    data: File | null,
    key: string,
    targetDir?: string,
  ): Promise<RestoredFile> => {
    const form = new FormData();
    form.append('file', file);
    if (data) form.append('data', data);
    form.append('key', key);
    if (targetDir) {
      form.append('target_dir', targetDir);
      const saved = await request<Omit<RestoredFile, 'url'>>('/api/deanonymize/file', {
        method: 'POST',
        body: form,
      });
      return { ...saved, url: null };
    }
    const headers = new Headers();
    if (csrfToken) headers.set('X-CSRF-Token', csrfToken);
    const resp = await fetch('/api/deanonymize/file', {
      method: 'POST',
      body: form,
      headers,
      credentials: 'same-origin',
    });
    if (!resp.ok) throw await apiError(resp);
    const disposition = resp.headers.get('content-disposition') ?? '';
    const filename = /filename="([^"]+)"/.exec(disposition)?.[1] ?? file.name;
    return {
      filename,
      saved_to: null,
      restored: Number(resp.headers.get('x-restored-count') ?? 0),
      url: URL.createObjectURL(await resp.blob()),
    };
  },
};

// --- Logowanie (tryb serwerowy) ------------------------------------------------------
export interface Me {
  authenticated: boolean;
  mode: 'station' | 'server';
  login: string | null;
  display_name: string | null;
  permissions: string[];
  csrf: string | null;
}

/** Po tym czasie sprawdzanie sesji przy starcie kończy się błędem zamiast czekać bez końca. */
export const SESSION_CHECK_TIMEOUT_MS = 20_000;

/** Żądanie przerwane po `ms` milisekundach (AbortError), żeby ekran nie czekał w nieskończoność. */
async function requestWithTimeout<T>(path: string, ms: number): Promise<T> {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), ms);
  try {
    return await request<T>(path, { signal: controller.signal });
  } finally {
    clearTimeout(timer);
  }
}

export const authApi = {
  me: (timeoutMs = SESSION_CHECK_TIMEOUT_MS) => requestWithTimeout<Me>('/api/auth/me', timeoutMs),
  login: (login: string, password: string) =>
    request<Me>('/api/auth/login', json('POST', { login, password })),
  logout: () => request<void>('/api/auth/logout', { method: 'POST' }),
};

// --- Dziennik audytu ---------------------------------------------------------------
export interface AuditEntry {
  id: number;
  at: string;
  user: string;
  operation: string;
  filename: string | null;
  counts: Record<string, number>;
  success: boolean;
  /** Eksport: sposób anonimizacji (labels/blackout). */
  mode?: string | null;
}

export interface AuditStats {
  days: number;
  operations: Record<string, number>;
  entities: Record<string, number>;
  users: Record<string, number>;
}

export const auditApi = {
  list: (params: { user?: string; operation?: string; limit?: number; offset?: number }) => {
    const q = new URLSearchParams();
    Object.entries(params).forEach(([k, v]) => {
      if (v !== undefined && v !== '') q.set(k, String(v));
    });
    return request<{ total: number; entries: AuditEntry[] }>(`/api/audit?${q.toString()}`);
  },
  stats: (days = 30) => request<AuditStats>(`/api/audit/stats?days=${days}`),
};

// --- Aktualizacje (GitHub Releases), tylko administrator ----------------------------------
export type UpdateState =
  'disabled' | 'idle' | 'checking' | 'up_to_date' | 'available' | 'downloading' | 'ready' | 'error';

export interface UpdateRelease {
  version: string;
  notes: string;
  published_at: string | null;
  page_url: string;
  installer_name: string;
  installer_size: number;
}

export interface UpdateStatus {
  current_version: string;
  enabled: boolean;
  policy_disabled: boolean;
  status: UpdateState;
  release: UpdateRelease | null;
  downloaded: number;
  total: number;
  error: string | null;
  installer_path: string | null;
  checked_at: string | null;
  last_check_failed: boolean;
}

export const updatesApi = {
  status: () => request<UpdateStatus>('/api/updates'),
  check: () => request<UpdateStatus>('/api/updates/check', { method: 'POST' }),
  download: () => request<UpdateStatus>('/api/updates/download', { method: 'POST' }),
  setEnabled: (enabled: boolean) =>
    request<UpdateStatus>('/api/updates/settings', json('PUT', { enabled })),
};
