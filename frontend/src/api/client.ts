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

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(path, { credentials: 'same-origin', ...init });
  if (!resp.ok) {
    let message = `HTTP ${resp.status}`;
    try {
      const body = (await resp.json()) as { detail?: unknown };
      if (typeof body.detail === 'string') message = body.detail;
    } catch {
      // brak treści JSON
    }
    throw new ApiError(resp.status, message);
  }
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
