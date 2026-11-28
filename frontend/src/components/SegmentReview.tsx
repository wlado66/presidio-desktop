import { Button, Caption1, Card, Dropdown, Option, makeStyles } from '@fluentui/react-components';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import type { Detection, SegmentState } from '../api/client';
import { entityLabel } from '../entities';
import { HighlightedText } from './HighlightedText';

const useStyles = makeStyles({
  card: { display: 'grid', gap: '8px' },
  add: { display: 'flex', flexWrap: 'wrap', gap: '8px', alignItems: 'center' },
});

interface Props {
  segment: SegmentState;
  entityOptions: string[];
  /** Ręczne oznaczenie fragmentu zaznaczonego myszą w podglądzie. */
  onAdd: (detection: Detection) => void;
}

/**
 * Podgląd jednego fragmentu dokumentu: podświetlenia wykryć (odznaczone są przekreślone)
 * i ręczne dodawanie fragmentów, których silnik nie wykrył. Zaznaczanie i odznaczanie
 * wykryć odbywa się na liście wykryć (DetectionTable).
 */
export function SegmentReview({ segment, entityOptions, onAdd }: Props) {
  const styles = useStyles();
  const { t } = useTranslation();
  const [selected, setSelected] = useState<number | null>(null);
  const [range, setRange] = useState<[number, number] | null>(null);
  const [entity, setEntity] = useState('PERSON');

  return (
    <Card className={styles.card}>
      <Caption1>{segment.location}</Caption1>
      <HighlightedText
        text={segment.text}
        detections={segment.detections}
        selected={selected}
        onSelect={setSelected}
        onSelectText={(start, end) => setRange([start, end])}
        compact
      />
      {range && (
        <div className={styles.add}>
          <Caption1>
            {t('documents.add_selection')} „{segment.text.slice(range[0], range[1])}”
          </Caption1>
          <Dropdown
            size="small"
            value={entityLabel(t, entity)}
            selectedOptions={[entity]}
            onOptionSelect={(_, d) => setEntity(String(d.optionValue))}
          >
            {entityOptions.map((e) => (
              <Option key={e} value={e} text={entityLabel(t, e)}>
                {entityLabel(t, e)}
              </Option>
            ))}
          </Dropdown>
          <Button
            size="small"
            onClick={() => {
              onAdd({
                entity_type: entity,
                start: range[0],
                end: range[1],
                score: 1,
                manual: true,
              });
              setRange(null);
            }}
          >
            {t('documents.add')}
          </Button>
          <Button size="small" appearance="subtle" onClick={() => setRange(null)}>
            {t('common.cancel')}
          </Button>
        </div>
      )}
    </Card>
  );
}
