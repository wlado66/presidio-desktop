import { Tooltip, makeStyles, tokens } from '@fluentui/react-components';
import { useRef } from 'react';
import { useTranslation } from 'react-i18next';
import type { Detection } from '../api/client';
import { entityColor, entityLabel } from '../entities';

const useStyles = makeStyles({
  box: {
    whiteSpace: 'pre-wrap',
    wordBreak: 'break-word',
    lineHeight: '1.9',
    padding: '12px',
    minHeight: '160px',
    borderRadius: tokens.borderRadiusMedium,
    border: `1px solid ${tokens.colorNeutralStroke1}`,
    backgroundColor: tokens.colorNeutralBackground1,
    overflowY: 'auto',
    // Zaznaczanie myszą musi działać nawet, gdy okno (np. pywebview) blokuje je na body.
    userSelect: 'text',
    cursor: 'text',
  },
  mark: {
    color: '#1b1b1b',
    borderRadius: '3px',
    padding: '1px 2px',
    cursor: 'pointer',
    border: 'none',
    font: 'inherit',
  },
  compact: { minHeight: 'auto' },
  excluded: { opacity: 0.45, textDecorationLine: 'line-through' },
  selected: { outline: `2px solid ${tokens.colorBrandStroke1}`, outlineOffset: '1px' },
});

interface Props {
  text: string;
  detections: Detection[];
  selected: number | null;
  onSelect: (index: number) => void;
  /** Zaznaczenie fragmentu myszą (pozycje znaków w text) – do ręcznego dodawania wykryć. */
  onSelectText?: (start: number, end: number) => void;
  /** Menu podręczne zaznaczonego fragmentu (prawy przycisk, Shift+F10, klawisz menu). */
  onSelectionMenu?: (start: number, end: number, x: number, y: number) => void;
  /** Menu kliknięcia w wykrycie (lewy lub prawy przycisk, Enter). */
  onDetectionMenu?: (index: number, x: number, y: number) => void;
  /** Bez minimalnej wysokości (krótkie fragmenty dokumentu). */
  compact?: boolean;
}

function selectionOffsets(container: HTMLElement): [number, number] | null {
  const sel = window.getSelection();
  if (!sel || sel.rangeCount === 0 || sel.isCollapsed) return null;
  const range = sel.getRangeAt(0);
  if (!container.contains(range.startContainer) || !container.contains(range.endContainer)) {
    return null;
  }
  const before = document.createRange();
  before.selectNodeContents(container);
  before.setEnd(range.startContainer, range.startOffset);
  const start = before.toString().length;
  return [start, start + range.toString().length];
}

/** Tekst z kolorowo zaznaczonymi wykryciami. Nakładające się wykrycia: wygrywa pierwsze. */
export function HighlightedText({
  text,
  detections,
  selected,
  onSelect,
  onSelectText,
  onSelectionMenu,
  onDetectionMenu,
  compact,
}: Props) {
  const boxRef = useRef<HTMLDivElement>(null);
  const styles = useStyles();
  const { t } = useTranslation();
  const ordered = detections
    .map((d, index) => ({ d, index }))
    .sort((a, b) => a.d.start - b.d.start || b.d.end - a.d.end);

  const parts: React.ReactNode[] = [];
  let pos = 0;
  for (const { d, index } of ordered) {
    if (d.start < pos) continue;
    if (d.start > pos) parts.push(text.slice(pos, d.start));
    parts.push(
      <Tooltip
        key={`${index}-${d.start}`}
        content={`${entityLabel(t, d.entity_type)} · ${Math.round(d.score * 100)}%${
          d.excluded ? ` · ${t('review.excluded')}` : ''
        }`}
        relationship="label"
      >
        <mark
          role="button"
          tabIndex={0}
          className={`${styles.mark} ${selected === index ? styles.selected : ''} ${
            d.excluded ? styles.excluded : ''
          }`}
          style={{ backgroundColor: entityColor(d.entity_type) }}
          onClick={(e) => {
            onSelect(index);
            onDetectionMenu?.(index, e.clientX, e.clientY);
          }}
          onContextMenu={(e) => {
            if (!onDetectionMenu) return;
            const offsets = boxRef.current ? selectionOffsets(boxRef.current) : null;
            if (offsets && offsets[1] > offsets[0] && onSelectionMenu) return; // zaznaczenie
            e.preventDefault();
            e.stopPropagation();
            onSelect(index);
            onDetectionMenu(index, e.clientX, e.clientY);
          }}
          onKeyDown={(e) => {
            if (e.key !== 'Enter' && e.key !== ' ') return;
            e.preventDefault();
            onSelect(index);
            const r = e.currentTarget.getBoundingClientRect();
            onDetectionMenu?.(index, r.left, r.bottom);
          }}
          data-entity={d.entity_type}
        >
          {text.slice(d.start, d.end)}
        </mark>
      </Tooltip>,
    );
    pos = d.end;
  }
  if (pos < text.length) parts.push(text.slice(pos));
  const openSelectionMenu = (x?: number, y?: number) => {
    if (!onSelectionMenu || !boxRef.current) return false;
    const offsets = selectionOffsets(boxRef.current);
    if (!offsets || offsets[1] <= offsets[0]) return false;
    if (x === undefined || y === undefined) {
      const rect = window.getSelection()?.getRangeAt(0).getBoundingClientRect();
      x = rect?.left ?? 0;
      y = rect?.bottom ?? 0;
    }
    onSelectionMenu(offsets[0], offsets[1], x, y);
    return true;
  };

  return (
    <div
      ref={boxRef}
      className={compact ? `${styles.box} ${styles.compact}` : styles.box}
      tabIndex={onSelectionMenu ? 0 : undefined}
      aria-label={onSelectionMenu ? t('review.menu.hint') : undefined}
      onMouseUp={() => {
        if (!onSelectText || !boxRef.current) return;
        const offsets = selectionOffsets(boxRef.current);
        if (offsets && offsets[1] > offsets[0]) onSelectText(offsets[0], offsets[1]);
      }}
      onContextMenu={(e) => {
        if (openSelectionMenu(e.clientX, e.clientY)) e.preventDefault();
      }}
      onKeyDown={(e) => {
        if (e.key === 'ContextMenu' || (e.shiftKey && e.key === 'F10')) {
          if (openSelectionMenu()) e.preventDefault();
        }
      }}
    >
      {parts}
    </div>
  );
}
