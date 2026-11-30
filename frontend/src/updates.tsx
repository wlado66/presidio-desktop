import { createContext, useCallback, useContext, useEffect, useMemo, useState } from 'react';
import type { ReactNode } from 'react';
import { updatesApi } from './api/client';
import type { UpdateStatus } from './api/client';

/** Stan aktualizacji wspólny dla komunikatu i ekranu Ustawień (tylko administrator). */
interface UpdatesContextValue {
  status: UpdateStatus | null;
  dismissed: boolean;
  dismiss: () => void;
  check: () => Promise<UpdateStatus | null>;
  download: () => Promise<void>;
  setEnabled: (enabled: boolean) => Promise<void>;
  error: string | null;
}

const UpdatesContext = createContext<UpdatesContextValue | null>(null);
const POLL_MS = 1000;
const DISMISS_KEY = 'anonimizator.update.dismissed';

function readDismissed(): string | null {
  try {
    return sessionStorage.getItem(DISMISS_KEY);
  } catch {
    return null;
  }
}

export function UpdatesProvider({ admin, children }: { admin: boolean; children: ReactNode }) {
  const [status, setStatus] = useState<UpdateStatus | null>(null);
  const [dismissedVersion, setDismissedVersion] = useState<string | null>(readDismissed);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setStatus(await updatesApi.status());
    } catch {
      setStatus(null); // brak uprawnień albo starszy backend: bez komunikatu
    }
  }, []);

  useEffect(() => {
    if (admin) void load();
  }, [admin, load]);

  // Sprawdzanie przy starcie i pobieranie trwają w tle: odpytujemy, dopóki się nie skończą.
  const busy = status?.status === 'checking' || status?.status === 'downloading';
  useEffect(() => {
    if (!admin || !busy) return;
    const timer = window.setInterval(() => void load(), POLL_MS);
    return () => window.clearInterval(timer);
  }, [admin, busy, load]);

  const dismiss = useCallback(() => {
    const version = status?.release?.version ?? '';
    setDismissedVersion(version);
    try {
      sessionStorage.setItem(DISMISS_KEY, version);
    } catch {
      // bez pamięci sesji: komunikat wróci po odświeżeniu
    }
  }, [status]);

  const check = useCallback(async () => {
    setError(null);
    try {
      const next = await updatesApi.check();
      setStatus(next);
      setDismissedVersion(null);
      return next;
    } catch (e) {
      setError((e as Error).message);
      return null;
    }
  }, []);

  const download = useCallback(async () => {
    setError(null);
    try {
      setStatus(await updatesApi.download());
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  const setEnabled = useCallback(async (enabled: boolean) => {
    setError(null);
    try {
      setStatus(await updatesApi.setEnabled(enabled));
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  const value = useMemo<UpdatesContextValue>(
    () => ({
      status: admin ? status : null,
      dismissed: !!status?.release && dismissedVersion === status.release.version,
      dismiss,
      check,
      download,
      setEnabled,
      error,
    }),
    [admin, status, dismissedVersion, dismiss, check, download, setEnabled, error],
  );
  return <UpdatesContext.Provider value={value}>{children}</UpdatesContext.Provider>;
}

export function useUpdates(): UpdatesContextValue {
  const ctx = useContext(UpdatesContext);
  if (!ctx) throw new Error('useUpdates poza UpdatesProvider');
  return ctx;
}
