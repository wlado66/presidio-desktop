import {
  Badge,
  Button,
  Caption1,
  Card,
  Dropdown,
  Option,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { DismissRegular } from '@fluentui/react-icons';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import type { Detection, SegmentState } from '../api/client';
import { entityColor, entityLabel } from '../entities';
import { HighlightedText } from './HighlightedText';

const useStyles = makeStyles({
  card: { display: 'grid', gap: '8px' },
  chips: { display: 'flex', flexWrap: 'wrap', gap: '6px' },
  chip: {
    display: 'inline-flex',
    alignItems: 'center',
    gap: '4px',
    padding: '2px 4px 2px 8px',
    borderRadius: tokens.borderRadiusMedium,
    color: '#1b1b1b',
  },
  add: { display: 'flex', flexWrap: 'wrap', gap: '8px', alignItems: 'center' },
});

interface Props {
  segment: SegmentState;
  entityOptions: string[];
  onChange: (detections: Detection[]) => void;
}

/** Przegląd jednego fragmentu dokumentu: podświetlenia, usuwanie i ręczne dodawanie wykryć. */
export function SegmentReview({ segment, entityOptions, onChange }: Props) {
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
      {segment.detections.length > 0 && (
        <div className={styles.chips}>
          {segment.detections.map((d, i) => (
            <span
              key={`${d.start}-${d.end}-${d.entity_type}`}
              className={styles.chip}
              style={{ backgroundColor: entityColor(d.entity_type) }}
            >
              {entityLabel(t, d.entity_type)}: {segment.text.slice(d.start, d.end)} (
              {Math.round(d.score * 100)}%)
              {d.manual && (
                <Badge size="small" appearance="outline">
                  {t('text.manual')}
                </Badge>
              )}
              <Button
                size="small"
                appearance="transparent"
                icon={<DismissRegular />}
                aria-label={t('text.remove')}
                title={t('text.remove')}
                onClick={() => onChange(segment.detections.filter((_, j) => j !== i))}
              />
            </span>
          ))}
        </div>
      )}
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
              onChange([
                ...segment.detections,
                { entity_type: entity, start: range[0], end: range[1], score: 1, manual: true },
              ]);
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
