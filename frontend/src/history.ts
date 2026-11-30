import { useCallback, useEffect, useRef, useState } from 'react';

const LIMIT = 100;

/**
 * Historia ręcznych zmian (cofnij/ponów) na migawkach stanu przeglądu.
 * Strona trzyma bieżący stan; przed każdą zmianą woła `record(poprzedni)`.
 */
export function useUndoRedo<T>() {
  const past = useRef<T[]>([]);
  const future = useRef<T[]>([]);
  const [, setVersion] = useState(0);
  const bump = () => setVersion((v) => v + 1);

  const record = useCallback((previous: T) => {
    past.current = [...past.current.slice(-(LIMIT - 1)), previous];
    future.current = [];
    bump();
  }, []);

  const undo = useCallback((current: T): T | null => {
    const previous = past.current.at(-1);
    if (previous === undefined) return null;
    past.current = past.current.slice(0, -1);
    future.current = [...future.current, current];
    bump();
    return previous;
  }, []);

  const redo = useCallback((current: T): T | null => {
    const next = future.current.at(-1);
    if (next === undefined) return null;
    future.current = future.current.slice(0, -1);
    past.current = [...past.current, current];
    bump();
    return next;
  }, []);

  const reset = useCallback(() => {
    past.current = [];
    future.current = [];
    bump();
  }, []);

  return {
    record,
    undo,
    redo,
    reset,
    canUndo: past.current.length > 0,
    canRedo: future.current.length > 0,
  };
}

function isEditable(target: EventTarget | null) {
  if (!(target instanceof HTMLElement)) return false;
  return (
    target.isContentEditable ||
    ['INPUT', 'TEXTAREA', 'SELECT'].includes(target.tagName) ||
    target.getAttribute('role') === 'textbox'
  );
}

/**
 * Ctrl+Z – cofnij, Ctrl+Y lub Ctrl+Shift+Z – ponów (także Cmd na macOS).
 * W polach edycji tekstu skróty działają jak zwykle (cofanie pisania).
 */
export function useUndoShortcuts(onUndo: () => void, onRedo: () => void, enabled = true) {
  useEffect(() => {
    if (!enabled) return;
    const handler = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey) || e.altKey || isEditable(e.target)) return;
      const key = e.key.toLowerCase();
      if (key === 'z' && !e.shiftKey) {
        e.preventDefault();
        onUndo();
      } else if (key === 'y' || (key === 'z' && e.shiftKey)) {
        e.preventDefault();
        onRedo();
      }
    };
    window.addEventListener('keydown', handler);
    return () => window.removeEventListener('keydown', handler);
  }, [onUndo, onRedo, enabled]);
}
