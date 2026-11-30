import { Caption1, Card, makeStyles } from '@fluentui/react-components';
import { useState } from 'react';
import type { SegmentState } from '../api/client';
import { HighlightedText } from './HighlightedText';

const useStyles = makeStyles({
  card: { display: 'grid', gap: '8px' },
});

interface Props {
  segment: SegmentState;
  /** Menu podręczne zaznaczonego fragmentu („Anonimizuj jako…”). */
  onSelectionMenu: (start: number, end: number, x: number, y: number) => void;
  /** Menu klikniętego wykrycia (usuń, zmień typ, popraw zakres…). */
  onDetectionMenu: (index: number, x: number, y: number) => void;
}

/**
 * Podgląd jednego fragmentu dokumentu: podświetlenia wykryć (odznaczone są przekreślone).
 * Ręczne zmiany przez menu podręczne (ReviewMenu na stronie Dokumenty).
 */
export function SegmentReview({ segment, onSelectionMenu, onDetectionMenu }: Props) {
  const styles = useStyles();
  const [selected, setSelected] = useState<number | null>(null);

  return (
    <Card className={styles.card}>
      <Caption1>{segment.location}</Caption1>
      <HighlightedText
        text={segment.text}
        detections={segment.detections}
        selected={selected}
        onSelect={setSelected}
        onSelectionMenu={onSelectionMenu}
        onDetectionMenu={onDetectionMenu}
        compact
      />
    </Card>
  );
}
