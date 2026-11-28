import { Tooltip, makeStyles, tokens } from '@fluentui/react-components';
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
  },
  mark: {
    color: '#1b1b1b',
    borderRadius: '3px',
    padding: '1px 2px',
    cursor: 'pointer',
    border: 'none',
    font: 'inherit',
  },
  selected: { outline: `2px solid ${tokens.colorBrandStroke1}`, outlineOffset: '1px' },
});

interface Props {
  text: string;
  detections: Detection[];
  selected: number | null;
  onSelect: (index: number) => void;
}

/** Tekst z kolorowo zaznaczonymi wykryciami. Nakładające się wykrycia: wygrywa pierwsze. */
export function HighlightedText({ text, detections, selected, onSelect }: Props) {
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
        content={`${entityLabel(t, d.entity_type)} · ${Math.round(d.score * 100)}%`}
        relationship="label"
      >
        <mark
          role="button"
          tabIndex={0}
          className={`${styles.mark} ${selected === index ? styles.selected : ''}`}
          style={{ backgroundColor: entityColor(d.entity_type) }}
          onClick={() => onSelect(index)}
          onKeyDown={(e) => (e.key === 'Enter' || e.key === ' ') && onSelect(index)}
          data-entity={d.entity_type}
        >
          {text.slice(d.start, d.end)}
        </mark>
      </Tooltip>,
    );
    pos = d.end;
  }
  if (pos < text.length) parts.push(text.slice(pos));
  return <div className={styles.box}>{parts}</div>;
}
