import { useCallback, useRef, useState } from 'react';
import { documentsApi, type WorkItem } from './api/client';
import { useUndoRedo } from './history';
import { diffSegments, type ReviewEdit, type Snapshot } from './review';

export function snapshotOf(item: WorkItem): Snapshot {
  return {
    detections: Object.fromEntries(item.segments.map((s) => [s.id, s.detections])),
    regions: item.regions ?? [],
  };
}

function withSnapshot(item: WorkItem, snap: Snapshot): WorkItem {
  return {
    ...item,
    regions: snap.regions,
    segments: item.segments.map((s) =>
      snap.detections[s.id] === s.detections ? s : { ...s, detections: snap.detections[s.id] },
    ),
  };
}

interface Options {
  fail: (e: unknown) => void;
  /** Odświeżenie listy plików roboczych po zapisie. */
  reload: () => Promise<void>;
  /** Wywoływane od razu przy każdej zmianie (przed zapisem na serwerze). */
  onChange?: () => void;
  /** Wywoływane po zapisaniu zmiany na serwerze (np. odświeżenie podglądu wyniku). */
  onSaved?: () => void;
  busy: boolean;
}

/**
 * Stan przeglądu pliku roboczego (Dokumenty, Obrazy): bieżący plik bez czekania na render,
 * kolejka zapisów (szybkie klikanie nie gubi zmian, przełączenie pliku i eksport czekają
 * na zapis) oraz cofnij/ponów.
 */
export function useWorkReview({ fail, reload, onChange, onSaved, busy }: Options) {
  const [item, setItem] = useState<WorkItem | null>(null);
  const itemRef = useRef<WorkItem | null>(null);
  const saves = useRef<Promise<unknown>>(Promise.resolve());
  const history = useUndoRedo<Snapshot>();

  const showItem = useCallback((next: WorkItem | null) => {
    itemRef.current = next;
    setItem(next);
  }, []);

  const queueSave = useCallback(<T>(save: () => Promise<T>): Promise<T> => {
    const run = saves.current.then(save, save);
    saves.current = run.catch(() => undefined);
    return run;
  }, []);

  /** Zapis stanu przeglądu: od razu w interfejsie, w tle na serwerze (kolejka zapisów). */
  const saveReview = async (
    next: Snapshot,
    action: ReviewEdit['action'],
    changed: string[],
    regionsChanged: boolean,
  ) => {
    const current = itemRef.current;
    if (!current) return;
    showItem(withSnapshot(current, next));
    onChange?.();
    try {
      await queueSave(() =>
        documentsApi.review(
          current.id,
          action,
          changed.map((id) => ({ segment_id: id, detections: next.detections[id] })),
          regionsChanged ? next.regions : null,
        ),
      );
      onSaved?.();
      await reload();
    } catch (e) {
      fail(e);
    }
  };

  const apply = (edit: ReviewEdit | null) => {
    const current = itemRef.current;
    if (!current || !edit) return;
    history.record(snapshotOf(current));
    void saveReview(edit.next, edit.action, edit.changed, Boolean(edit.regionsChanged));
  };

  const step = (direction: 'undo' | 'redo', afterStep?: () => void) => {
    const current = itemRef.current;
    if (!current || busy) return;
    const now = snapshotOf(current);
    const target = direction === 'undo' ? history.undo(now) : history.redo(now);
    if (!target) return;
    afterStep?.();
    void saveReview(target, direction, diffSegments(now, target), target.regions !== now.regions);
  };

  return {
    item,
    itemRef,
    showItem,
    saves,
    history,
    apply,
    step,
    snapshot: item ? snapshotOf(item) : null,
  };
}
