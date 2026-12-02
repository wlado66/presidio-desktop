import { useEffect, useState } from 'react';

/** Most do okna aplikacji (pywebview). W przeglądarce (tryb serwerowy) go nie ma. */
interface DesktopApi {
  pick_files: (kind?: 'documents' | 'images') => Promise<string[]>;
  pick_folder: () => Promise<string | null>;
  /** Zamyka aplikację i uruchamia pobrany, sprawdzony instalator (false: brak instalatora). */
  install_update?: () => Promise<boolean>;
}

declare global {
  interface Window {
    pywebview?: { api: DesktopApi };
  }
}

export function isDesktop(): boolean {
  return typeof window !== 'undefined' && !!window.pywebview?.api?.pick_files;
}

export async function pickFiles(kind: 'documents' | 'images' = 'documents'): Promise<string[]> {
  return isDesktop() ? window.pywebview!.api.pick_files(kind) : [];
}

export async function pickFolder(): Promise<string | null> {
  return isDesktop() ? window.pywebview!.api.pick_folder() : null;
}

export function canInstallUpdate(): boolean {
  return isDesktop() && typeof window.pywebview!.api.install_update === 'function';
}

export async function installUpdate(): Promise<boolean> {
  return canInstallUpdate() ? window.pywebview!.api.install_update!() : false;
}

/** true, gdy interfejs działa w oknie aplikacji (pywebview zgłasza gotowość po załadowaniu). */
export function useDesktop(): boolean {
  const [desktop, setDesktop] = useState(isDesktop());
  useEffect(() => {
    const onReady = () => setDesktop(isDesktop());
    window.addEventListener('pywebviewready', onReady);
    return () => window.removeEventListener('pywebviewready', onReady);
  }, []);
  return desktop;
}
