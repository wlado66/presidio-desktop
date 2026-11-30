import type { Detection, ManualAction, Region } from './api/client';

/** Szybkie typy w menu „Anonimizuj jako…” (pełna lista w „Więcej typów”). */
export const QUICK_TYPES = ['PERSON', 'PL_PESEL', 'ADDRESS', 'DOCUMENT_NUMBER', 'OTHER'];

const WORD = /[\p{L}\p{N}_@.\\/-]/u;
const isWord = (ch: string | undefined) => ch !== undefined && WORD.test(ch);

/** Zakres bez białych znaków na brzegach (zaznaczenie myszą często łapie spację). */
export function trimRange(text: string, start: number, end: number): [number, number] {
  while (start < end && /\s/.test(text[start])) start++;
  while (end > start && /\s/.test(text[end - 1])) end--;
  return [start, end];
}

/** Rozszerza zakres do granic słów (np. zaznaczone „owalsk” → „Kowalski”). */
export function toWordBounds(text: string, start: number, end: number): [number, number] {
  [start, end] = trimRange(text, start, end);
  while (start > 0 && isWord(text[start - 1]) && isWord(text[start])) start--;
  while (end < text.length && isWord(text[end]) && isWord(text[end - 1])) end++;
  return [start, end];
}

/** Rozszerza o jedno słowo w lewo lub w prawo. */
export function extendWord(
  text: string,
  start: number,
  end: number,
  side: 'left' | 'right',
): [number, number] {
  if (side === 'left') {
    let s = start;
    while (s > 0 && !isWord(text[s - 1])) s--;
    while (s > 0 && isWord(text[s - 1])) s--;
    return [s, end];
  }
  let e = end;
  while (e < text.length && !isWord(text[e])) e++;
  while (e < text.length && isWord(text[e])) e++;
  return [start, e];
}

/** Skraca o jedno słowo z lewej lub z prawej; null, gdy zostałoby puste. */
export function shrinkWord(
  text: string,
  start: number,
  end: number,
  side: 'left' | 'right',
): [number, number] | null {
  if (side === 'left') {
    let s = start;
    while (s < end && isWord(text[s])) s++;
    while (s < end && !isWord(text[s])) s++;
    return s < end ? [s, end] : null;
  }
  let e = end;
  while (e > start && isWord(text[e - 1])) e--;
  while (e > start && !isWord(text[e - 1])) e--;
  return e > start ? [start, e] : null;
}

function escapeRegExp(value: string) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, '\\$&');
}

/** Wszystkie wystąpienia frazy jako całych słów, z zachowaniem wielkości liter. */
export function findOccurrences(text: string, phrase: string): [number, number][] {
  if (!phrase.trim()) return [];
  const re = new RegExp(`(?<![\\p{L}\\p{N}_])${escapeRegExp(phrase)}(?![\\p{L}\\p{N}_])`, 'gu');
  const out: [number, number][] = [];
  for (const m of text.matchAll(re)) out.push([m.index, m.index + phrase.length]);
  return out;
}

const overlaps = (d: Detection, start: number, end: number) => d.start < end && d.end > start;

/**
 * Dodaje wykrycie ręczne. Wykrycia nachodzące na nowy zakres są usuwane: ręczna decyzja
 * użytkownika ma pierwszeństwo przed automatem (anonimizator nie łączy sprzecznych typów).
 */
export function addManual(
  list: Detection[],
  start: number,
  end: number,
  entity: string,
  text: string,
): Detection[] {
  const kept = list.filter((d) => !overlaps(d, start, end));
  const added: Detection = {
    entity_type: entity,
    start,
    end,
    score: 1,
    text: text.slice(start, end),
    manual: true,
  };
  return [...kept, added].sort((a, b) => a.start - b.start || a.end - b.end);
}

/** Dodaje ręczne wykrycia dla wszystkich wystąpień frazy, których jeszcze nic nie zakrywa. */
export function addAllOccurrences(
  list: Detection[],
  text: string,
  phrase: string,
  entity: string,
): { detections: Detection[]; added: number } {
  let detections = list;
  let added = 0;
  for (const [s, e] of findOccurrences(text, phrase)) {
    const done = detections.some(
      (d) =>
        !d.excluded &&
        d.start <= s &&
        d.end >= e &&
        // dłuższe wykrycie zakrywa frazę; to samo – tylko gdy ma już wybrany typ
        (d.end - d.start > e - s || d.entity_type === entity),
    );
    if (done) continue;
    detections = addManual(detections, s, e, entity, text);
    added++;
  }
  return { detections, added };
}

/** Usuwa wykrycia, których tekst jest równy podanej frazie. */
export function removeSame(
  list: Detection[],
  text: string,
  phrase: string,
): { detections: Detection[]; removed: Detection[] } {
  const removed = list.filter((d) => text.slice(d.start, d.end) === phrase);
  return { detections: list.filter((d) => !removed.includes(d)), removed };
}

/** Zmienia zakres wykrycia (staje się ręczne: użytkownik je poprawił). */
export function resize(d: Detection, start: number, end: number, text: string): Detection {
  return { ...d, start, end, text: text.slice(start, end), manual: true, score: 1 };
}

// --- edycje przeglądu na migawkach (cofnij/ponów, wiele fragmentów naraz) -----------------

/** Stan przeglądu: wykrycia każdego fragmentu (id → lista) i ręczne prostokąty. */
export interface Snapshot {
  detections: Record<string, Detection[]>;
  regions: Region[];
}

/** Wynik edycji: nowy stan, zmienione fragmenty i typy (do zapisu i dziennika). */
export interface ReviewEdit {
  action: ManualAction;
  next: Snapshot;
  changed: string[];
  types: string[];
  regionsChanged?: boolean;
}

type Texts = Record<string, string>;

function edit(
  snap: Snapshot,
  action: ManualAction,
  updates: Record<string, Detection[]>,
  types: string[],
): ReviewEdit | null {
  const changed = Object.keys(updates).filter((id) => updates[id] !== snap.detections[id]);
  if (!changed.length) return null;
  return {
    action,
    next: { ...snap, detections: { ...snap.detections, ...updates } },
    changed,
    types,
  };
}

export function editAdd(
  snap: Snapshot,
  texts: Texts,
  segmentId: string,
  start: number,
  end: number,
  entity: string,
  all: boolean,
): ReviewEdit | null {
  [start, end] = trimRange(texts[segmentId], start, end);
  if (start >= end) return null;
  if (!all) {
    const list = addManual(snap.detections[segmentId] ?? [], start, end, entity, texts[segmentId]);
    return edit(snap, 'add', { [segmentId]: list }, [entity]);
  }
  const phrase = texts[segmentId].slice(start, end);
  const updates: Record<string, Detection[]> = {};
  const types: string[] = [];
  for (const [id, text] of Object.entries(texts)) {
    const { detections, added } = addAllOccurrences(
      snap.detections[id] ?? [],
      text,
      phrase,
      entity,
    );
    if (added) {
      updates[id] = detections;
      types.push(...Array<string>(added).fill(entity));
    }
  }
  return edit(snap, 'add_all', updates, types);
}

export function editRemove(snap: Snapshot, segmentId: string, index: number): ReviewEdit | null {
  const list = snap.detections[segmentId] ?? [];
  const d = list[index];
  if (!d) return null;
  return edit(snap, 'remove', { [segmentId]: list.filter((_, i) => i !== index) }, [d.entity_type]);
}

export function editChangeType(
  snap: Snapshot,
  segmentId: string,
  index: number,
  entity: string,
): ReviewEdit | null {
  const list = snap.detections[segmentId] ?? [];
  const d = list[index];
  if (!d || d.entity_type === entity) return null;
  const next = list.map((x, i) =>
    i === index ? { ...x, entity_type: entity, manual: true, score: 1 } : x,
  );
  return edit(snap, 'change_type', { [segmentId]: next }, [d.entity_type, entity]);
}

export function editResize(
  snap: Snapshot,
  texts: Texts,
  segmentId: string,
  index: number,
  start: number,
  end: number,
): ReviewEdit | null {
  const list = snap.detections[segmentId] ?? [];
  const d = list[index];
  if (!d || start >= end || (d.start === start && d.end === end)) return null;
  const resized = resize(d, start, end, texts[segmentId]);
  const others = list.filter((x, i) => i !== index && !(x.start < end && x.end > start));
  const next = [...others, resized].sort((a, b) => a.start - b.start || a.end - b.end);
  return edit(snap, 'resize', { [segmentId]: next }, [d.entity_type]);
}

export function editRemoveAll(
  snap: Snapshot,
  texts: Texts,
  segmentId: string,
  index: number,
): ReviewEdit | null {
  const d = snap.detections[segmentId]?.[index];
  if (!d) return null;
  const phrase = texts[segmentId].slice(d.start, d.end);
  const updates: Record<string, Detection[]> = {};
  const types: string[] = [];
  for (const [id, text] of Object.entries(texts)) {
    const { detections, removed } = removeSame(snap.detections[id] ?? [], text, phrase);
    if (removed.length) {
      updates[id] = detections;
      types.push(...removed.map((r) => r.entity_type));
    }
  }
  return edit(snap, 'remove_all', updates, types);
}

export function editApplyAll(
  snap: Snapshot,
  texts: Texts,
  segmentId: string,
  index: number,
): ReviewEdit | null {
  const d = snap.detections[segmentId]?.[index];
  if (!d) return null;
  return editAdd(snap, texts, segmentId, d.start, d.end, d.entity_type, true);
}

/** Zaznaczenie/odznaczenie: jedno wykrycie (index) albo wszystkie danego typu (null = każdy). */
export function editInclude(
  snap: Snapshot,
  included: boolean,
  target: { segmentId: string; index: number } | { entityType: string | null },
): ReviewEdit | null {
  const updates: Record<string, Detection[]> = {};
  const types: string[] = [];
  for (const [id, list] of Object.entries(snap.detections)) {
    let touched = false;
    const next = list.map((d, i) => {
      const match =
        'segmentId' in target
          ? target.segmentId === id && target.index === i
          : target.entityType === null || d.entity_type === target.entityType;
      if (!match || Boolean(d.excluded) === !included) return d;
      touched = true;
      types.push(d.entity_type);
      return { ...d, excluded: !included };
    });
    if (touched) updates[id] = next;
  }
  return edit(snap, included ? 'include' : 'exclude', updates, types);
}

export function editRegions(snap: Snapshot, regions: Region[], added: boolean): ReviewEdit {
  return {
    action: added ? 'add_area' : 'remove_area',
    next: { ...snap, regions },
    changed: [],
    types: ['MANUAL_AREA'],
    regionsChanged: true,
  };
}

/** Fragmenty, które różnią się między dwoma stanami (do zapisu po cofnięciu/ponowieniu). */
export function diffSegments(a: Snapshot, b: Snapshot): string[] {
  const ids = new Set([...Object.keys(a.detections), ...Object.keys(b.detections)]);
  return [...ids].filter((id) => a.detections[id] !== b.detections[id]);
}
