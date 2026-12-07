import { Caption1, makeStyles, tokens } from '@fluentui/react-components';
import { CheckmarkCircleRegular, WarningRegular } from '@fluentui/react-icons';
import { useTranslation } from 'react-i18next';
import type { ExportInfo } from '../api/client';

const useStyles = makeStyles({
  ok: { color: tokens.colorPaletteGreenForeground1 },
  warn: { color: tokens.colorPaletteRedForeground1 },
});

/** Weryfikacja po eksporcie: oryginał bez zmian, brak wykrytych wartości, przypis. */
export function ExportChecks({ info }: { info: ExportInfo }) {
  const styles = useStyles();
  const { t } = useTranslation();
  return (
    <>
      <Caption1 className={info.original_unchanged ? styles.ok : styles.warn}>
        {info.original_unchanged ? <CheckmarkCircleRegular /> : <WarningRegular />}{' '}
        {info.original_unchanged
          ? t('documents.verified_original')
          : t('documents.original_changed')}
      </Caption1>
      <Caption1 className={info.leaked_values === 0 ? styles.ok : styles.warn}>
        {info.leaked_values === 0 ? <CheckmarkCircleRegular /> : <WarningRegular />}{' '}
        {info.leaked_values === 0
          ? t('documents.no_leaks')
          : t('documents.leaks', { count: info.leaked_values })}
      </Caption1>
      {info.style === 'blackout' && (
        <Caption1 className={styles.ok}>
          <CheckmarkCircleRegular /> {t('masking.exported_blackout')}
        </Caption1>
      )}
      {info.note_added && (
        <Caption1 className={info.note_values ? styles.warn : styles.ok}>
          {info.note_values ? <WarningRegular /> : <CheckmarkCircleRegular />}{' '}
          {info.note_values
            ? t('note.values_in_note', { count: info.note_values })
            : info.note_file
              ? t('note.added_file')
              : t('note.added')}
        </Caption1>
      )}
    </>
  );
}
