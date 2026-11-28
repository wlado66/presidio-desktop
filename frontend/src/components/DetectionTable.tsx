import {
  Badge,
  Body1Strong,
  Button,
  Caption1,
  Checkbox,
  Dropdown,
  Field,
  Option,
  Table,
  TableBody,
  TableCell,
  TableHeader,
  TableHeaderCell,
  TableRow,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { DeleteRegular } from '@fluentui/react-icons';
import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import type { Detection } from '../api/client';
import { entityColor, entityLabel } from '../entities';

const useStyles = makeStyles({
  wrap: { display: 'grid', gap: '8px', minWidth: 0 },
  toolbar: { display: 'flex', flexWrap: 'wrap', gap: '8px', alignItems: 'flex-end' },
  fragment: { wordBreak: 'break-word' },
  excluded: { color: tokens.colorNeutralForeground4, textDecorationLine: 'line-through' },
  swatch: {
    display: 'inline-block',
    width: '10px',
    height: '10px',
    borderRadius: '2px',
    marginRight: '6px',
  },
  rowSelected: { backgroundColor: tokens.colorNeutralBackground1Selected },
  narrow: { width: '44px' },
});

export interface DetectionRow {
  /** Stały klucz wiersza (np. „segment:indeks”). */
  key: string;
  detection: Detection;
  /** Wykryty fragment tekstu. */
  text: string;
  /** Strona, akapit, arkusz… (dokumenty). */
  location?: string;
}

interface Props {
  rows: DetectionRow[];
  onToggle: (key: string, included: boolean) => void;
  /** Zaznacz/odznacz wszystkie; entityType = null oznacza wszystkie typy. */
  onSetAll: (included: boolean, entityType: string | null) => void;
  onRemove?: (key: string) => void;
  selectedKey?: string | null;
  onRowClick?: (key: string) => void;
  showLocation?: boolean;
  disabled?: boolean;
}

const ALL = '__all__';

/** Lista wykryć do przeglądu: checkbox (domyślnie zaznaczony), typ, fragment, miejsce, pewność. */
export function DetectionTable({
  rows,
  onToggle,
  onSetAll,
  onRemove,
  selectedKey,
  onRowClick,
  showLocation,
  disabled,
}: Props) {
  const styles = useStyles();
  const { t } = useTranslation();
  const [filter, setFilter] = useState(ALL);

  const types = useMemo(
    () => Array.from(new Set(rows.map((r) => r.detection.entity_type))).sort(),
    [rows],
  );
  const activeFilter = filter !== ALL && types.includes(filter) ? filter : ALL;
  const visible =
    activeFilter === ALL ? rows : rows.filter((r) => r.detection.entity_type === activeFilter);
  const selectedCount = rows.filter((r) => !r.detection.excluded).length;
  const filterType = activeFilter === ALL ? null : activeFilter;
  const title = t('text.detections', { count: rows.length });

  return (
    <div className={styles.wrap}>
      <Body1Strong>{title}</Body1Strong>
      <div className={styles.toolbar}>
        <Field label={t('review.filter')}>
          <Dropdown
            size="small"
            value={activeFilter === ALL ? t('review.filter_all') : entityLabel(t, activeFilter)}
            selectedOptions={[activeFilter]}
            onOptionSelect={(_, d) => setFilter(String(d.optionValue))}
          >
            <Option value={ALL} text={t('review.filter_all')}>
              {t('review.filter_all')}
            </Option>
            {types.map((e) => (
              <Option key={e} value={e} text={entityLabel(t, e)}>
                {entityLabel(t, e)}
              </Option>
            ))}
          </Dropdown>
        </Field>
        <Button size="small" disabled={disabled} onClick={() => onSetAll(true, filterType)}>
          {t('review.select_all')}
        </Button>
        <Button size="small" disabled={disabled} onClick={() => onSetAll(false, filterType)}>
          {t('review.select_none')}
        </Button>
        <Caption1 role="status">
          {t('review.selected_count', { selected: selectedCount, total: rows.length })}
        </Caption1>
      </div>
      <Table size="small" aria-label={title}>
        <TableHeader>
          <TableRow>
            <TableHeaderCell className={styles.narrow}>{t('review.col_include')}</TableHeaderCell>
            <TableHeaderCell>{t('text.col_type')}</TableHeaderCell>
            <TableHeaderCell>{t('text.col_text')}</TableHeaderCell>
            {showLocation && <TableHeaderCell>{t('review.col_location')}</TableHeaderCell>}
            <TableHeaderCell>{t('text.col_score')}</TableHeaderCell>
            {onRemove && <TableHeaderCell className={styles.narrow} />}
          </TableRow>
        </TableHeader>
        <TableBody>
          {visible.map(({ key, detection: d, text, location }) => (
            <TableRow
              key={key}
              className={selectedKey === key ? styles.rowSelected : undefined}
              onClick={onRowClick ? () => onRowClick(key) : undefined}
            >
              <TableCell onClick={(e) => e.stopPropagation()}>
                <Checkbox
                  checked={!d.excluded}
                  disabled={disabled}
                  aria-label={t('review.toggle', { text })}
                  onChange={(_, data) => onToggle(key, Boolean(data.checked))}
                />
              </TableCell>
              <TableCell>
                <span
                  className={styles.swatch}
                  style={{ backgroundColor: entityColor(d.entity_type) }}
                />
                {entityLabel(t, d.entity_type)}{' '}
                {d.manual && (
                  <Badge size="small" appearance="tint">
                    {t('text.manual')}
                  </Badge>
                )}
              </TableCell>
              <TableCell
                className={`${styles.fragment} ${d.excluded ? styles.excluded : ''}`}
                title={d.excluded ? t('review.excluded') : undefined}
              >
                {text}
              </TableCell>
              {showLocation && <TableCell>{location}</TableCell>}
              <TableCell>{Math.round(d.score * 100)}%</TableCell>
              {onRemove && (
                <TableCell>
                  <Button
                    size="small"
                    appearance="subtle"
                    icon={<DeleteRegular />}
                    disabled={disabled}
                    aria-label={t('text.remove')}
                    title={t('text.remove')}
                    onClick={(e) => {
                      e.stopPropagation();
                      onRemove(key);
                    }}
                  />
                </TableCell>
              )}
            </TableRow>
          ))}
        </TableBody>
      </Table>
    </div>
  );
}
