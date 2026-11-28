export type EngineState = 'not_started' | 'loading' | 'ready' | 'error';

export interface EngineStatus {
  state: EngineState;
  languages: string[];
  error: string | null;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(path, { credentials: 'same-origin', ...init });
  if (!resp.ok) throw new Error(`HTTP ${resp.status}`);
  return (await resp.json()) as T;
}

export const api = {
  engineStatus: () => request<EngineStatus>('/api/engine/status'),
  engineStart: () => request<EngineStatus>('/api/engine/start', { method: 'POST' }),
};
