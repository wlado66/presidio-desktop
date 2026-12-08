import { Caption1, Field, Radio, RadioGroup, makeStyles, tokens } from '@fluentui/react-components';
import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { DEFAULT_MASKING, maskingApi, type ExportStyle, type MaskingOptions } from '../api/client';

const useStyles = makeStyles({
  box: { display: 'flex', flexDirection: 'column', gap: '4px' },
  sample: {
    fontFamily: tokens.fontFamilyMonospace,
    padding: '0 4px',
    borderRadius: tokens.borderRadiusSmall,
    backgroundColor: tokens.colorNeutralBackground3,
  },
  black: {
    fontFamily: tokens.fontFamilyMonospace,
    color: '#000',
    backgroundColor: '#000',
    padding: '0 4px',
  },
});

/** Sposób anonimizacji z ustawień użytkownika; każda zmiana jest od razu zapamiętywana. */
export function useMaskingOptions() {
  const [masking, setMasking] = useState<MaskingOptions>(DEFAULT_MASKING);
  useEffect(() => {
    maskingApi
      .preferences()
      .then(setMasking)
      .catch(() => setMasking(DEFAULT_MASKING));
  }, []);
  const update = useCallback((next: MaskingOptions) => {
    setMasking(next);
    void maskingApi.savePreferences(next).catch(() => next);
  }, []);
  return { masking, setMasking: update };
}

interface Props {
  value: MaskingOptions;
  onChange: (m: MaskingOptions) => void;
}

/** Przełącznik „Sposób anonimizacji: Etykiety / Czarne zacienienie” przy eksporcie. */
export function MaskingChooser({ value, onChange }: Props) {
  const styles = useStyles();
  const { t } = useTranslation();
  return (
    <div className={styles.box}>
      <Field label={t('masking.label')}>
        <RadioGroup
          layout="horizontal"
          value={value.style}
          onChange={(_, d) => onChange({ ...value, style: d.value as ExportStyle })}
        >
          <Radio
            value="labels"
            label={
              <>
                {t('masking.labels')}{' '}
                <span className={styles.sample}>{t('masking.labels_sample')}</span>
              </>
            }
          />
          <Radio
            value="blackout"
            label={
              <>
                {t('masking.blackout')}{' '}
                <span className={styles.black} aria-hidden>
                  {'\u00a0'.repeat(8)}
                </span>
              </>
            }
          />
        </RadioGroup>
      </Field>
      <Caption1>
        {value.style === 'blackout'
          ? t('masking.blackout_hint', {
              length:
                value.block_length === null
                  ? t('masking.length_original_short')
                  : t('masking.length_fixed_short', { count: value.block_length }),
            })
          : t('masking.labels_hint')}
      </Caption1>
    </div>
  );
}
