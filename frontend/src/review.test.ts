import { act, renderHook } from '@testing-library/react';
import { expect, test } from 'vitest';
import type { Detection } from './api/client';
import { useUndoRedo } from './history';
import {
  diffSegments,
  editAdd,
  editApplyAll,
  editChangeType,
  editInclude,
  editRemove,
  editRemoveAll,
  editResize,
  extendWord,
  findOccurrences,
  shrinkWord,
  toWordBounds,
  type Snapshot,
} from './review';

const A = 'Jan Kowalski, login jkowalski. Kontakt: jkowalski oraz jkowalski2.';
const B = 'Podpis: jkowalski (Jan Kowalski)';
const texts = { a: A, b: B };
const person = (text: string, value: string): Detection => {
  const start = text.indexOf(value);
  return { entity_type: 'PERSON', start, end: start + value.length, score: 0.85 };
};
const snap = (): Snapshot => ({
  detections: { a: [person(A, 'Jan Kowalski')], b: [] },
  regions: [],
});

test('granice słów, rozszerzanie i skracanie zakresu', () => {
  const s = A.indexOf('owalsk');
  expect(A.slice(...toWordBounds(A, s, s + 6))).toBe('Kowalski');
  expect(A.slice(...toWordBounds(A, 0, 4))).toBe('Jan'); // „Jan ” bez spacji
  expect(A.slice(...extendWord(A, 0, 3, 'right'))).toBe('Jan Kowalski');
  const k = A.indexOf('Kowalski');
  expect(A.slice(...extendWord(A, k, k + 8, 'left'))).toBe('Jan Kowalski');
  expect(A.slice(...shrinkWord(A, 0, 12, 'left')!)).toBe('Kowalski');
  expect(A.slice(...shrinkWord(A, 0, 12, 'right')!)).toBe('Jan');
  expect(shrinkWord(A, 0, 3, 'left')).toBeNull();
});

test('wystąpienia tylko jako całe słowa i z wielkością liter', () => {
  expect(findOccurrences(A, 'jkowalski').map(([s]) => A.slice(s, s + 10))).toEqual([
    'jkowalski.',
    'jkowalski ',
  ]);
  expect(findOccurrences(A, 'Jkowalski')).toEqual([]);
});

test('dodanie ręczne zastępuje nachodzące wykrycie', () => {
  const s = A.indexOf('Kowalski');
  const e = editAdd(snap(), texts, 'a', s, s + 8, 'OTHER', false)!;
  expect(e.action).toBe('add');
  expect(e.changed).toEqual(['a']);
  expect(e.next.detections.a).toEqual([
    expect.objectContaining({ entity_type: 'OTHER', start: s, manual: true, text: 'Kowalski' }),
  ]);
});

test('anonimizuj wszystkie wystąpienia w wielu fragmentach', () => {
  const s = A.indexOf('jkowalski');
  const e = editAdd(snap(), texts, 'a', s, s + 9, 'USER_LOGIN', true)!;
  expect(e.action).toBe('add_all');
  expect(e.changed.sort()).toEqual(['a', 'b']);
  expect(e.types).toEqual(['USER_LOGIN', 'USER_LOGIN', 'USER_LOGIN']);
  const again = editAdd(e.next, texts, 'a', s, s + 9, 'USER_LOGIN', true);
  expect(again).toBeNull(); // nic nowego do oznaczenia
});

test('zastosuj do wszystkich, usuń wszystkie takie same, usuń jedno', () => {
  const all = editApplyAll(snap(), texts, 'a', 0)!;
  expect(all.next.detections.b.map((d) => B.slice(d.start, d.end))).toEqual(['Jan Kowalski']);
  const removed = editRemoveAll(all.next, texts, 'b', 0)!;
  expect(removed.action).toBe('remove_all');
  expect(removed.next.detections.a).toEqual([]);
  expect(removed.next.detections.b).toEqual([]);
  expect(editRemove(snap(), 'a', 0)!.next.detections.a).toEqual([]);
});

test('zmiana typu i zakresu oznacza wykrycie jako ręczne', () => {
  const changed = editChangeType(snap(), 'a', 0, 'OTHER')!;
  expect(changed.next.detections.a[0]).toMatchObject({ entity_type: 'OTHER', manual: true });
  expect(changed.types).toEqual(['PERSON', 'OTHER']);
  const resized = editResize(snap(), texts, 'a', 0, 4, 12)!;
  expect(resized.next.detections.a[0]).toMatchObject({ text: 'Kowalski', manual: true });
  expect(editResize(snap(), texts, 'a', 0, 0, 12)).toBeNull();
});

test('zaznaczanie i odznaczanie typami', () => {
  const off = editInclude(snap(), false, { entityType: 'PERSON' })!;
  expect(off.action).toBe('exclude');
  expect(off.next.detections.a[0].excluded).toBe(true);
  expect(editInclude(off.next, false, { entityType: null })).toBeNull();
});

test('cofnij i ponów na migawkach', () => {
  const { result } = renderHook(() => useUndoRedo<Snapshot>());
  const first = snap();
  const e = editRemove(first, 'a', 0)!;
  act(() => result.current.record(first));
  expect(result.current.canUndo).toBe(true);
  let back: Snapshot | null = null;
  act(() => {
    back = result.current.undo(e.next);
  });
  expect(back).toBe(first);
  expect(diffSegments(e.next, first)).toEqual(['a']);
  expect(result.current.canRedo).toBe(true);
  let forward: Snapshot | null = null;
  act(() => {
    forward = result.current.redo(first);
  });
  expect(forward).toBe(e.next);
  act(() => result.current.record(e.next));
  expect(result.current.canRedo).toBe(false); // nowa zmiana kasuje „ponów”
});
