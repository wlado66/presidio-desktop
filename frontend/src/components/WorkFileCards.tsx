import {
  Body1Strong,
  Button,
  Caption1,
  Card,
  CardHeader,
  Text,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import {
  ArrowDownloadRegular,
  DeleteRegular,
  DocumentLockRegular,
  DocumentRegular,
  ShieldCheckmarkRegular,
} from '@fluentui/react-icons';
import { useTranslation } from 'react-i18next';
import { triggerDownload, type ExportInfo, type WorkItem } from '../api/client';
import { ExportChecks } from './ExportChecks';

const useStyles = makeStyles({
  trio: {
    display: 'grid',
    gap: '12px',
    gridTemplateColumns: 'repeat(auto-fit, minmax(min(240px, 100%), 1fr))',
  },
  mono: { fontFamily: tokens.fontFamilyMonospace, wordBreak: 'break-all' },
});

function formatDate(iso: string, lang: string) {
  return new Date(iso).toLocaleString(lang === 'pl' ? 'pl-PL' : 'en-GB');
}

interface Props {
  item: WorkItem;
  expiresAt: string;
  lastExport: { info: ExportInfo; url: string } | null;
  onDelete: () => void;
}

/** Trzy pozycje wprost (CLAUDE.md): „Oryginał (bez zmian)”, „Plik roboczy”, „Eksport”. */
export function WorkFileCards({ item, expiresAt, lastExport, onDelete }: Props) {
  const styles = useStyles();
  const { t, i18n } = useTranslation();
  return (
    <div className={styles.trio}>
      <Card>
        <CardHeader
          image={<DocumentLockRegular fontSize={24} />}
          header={<Body1Strong>{t('documents.original')}</Body1Strong>}
        />
        <Caption1>{t('documents.original_note')}</Caption1>
        <Text>{item.filename}</Text>
        <Caption1>
          {t('documents.original_path')}: {item.source_path ?? t('documents.original_upload')}
        </Caption1>
        <Caption1 className={styles.mono} title={item.sha256}>
          {t('documents.checksum')}: {item.sha256.slice(0, 16)}…
        </Caption1>
      </Card>
      <Card>
        <CardHeader
          image={<DocumentRegular fontSize={24} />}
          header={<Body1Strong>{t('documents.working')}</Body1Strong>}
        />
        <Caption1>{t('documents.working_note')}</Caption1>
        <Caption1>
          {t('documents.expires', { date: formatDate(expiresAt, i18n.language) })}
        </Caption1>
        <Button size="small" icon={<DeleteRegular />} onClick={onDelete}>
          {t('documents.delete_working')}
        </Button>
      </Card>
      <Card>
        <CardHeader
          image={<ShieldCheckmarkRegular fontSize={24} />}
          header={<Body1Strong>{t('documents.export')}</Body1Strong>}
        />
        <Caption1>{t('documents.export_note')}</Caption1>
        {lastExport && (
          <>
            {lastExport.info.saved_to ? (
              <Caption1 className={styles.mono}>
                {t('documents.export_saved', { path: lastExport.info.saved_to })}
              </Caption1>
            ) : (
              <Button
                size="small"
                icon={<ArrowDownloadRegular />}
                onClick={() => triggerDownload(lastExport.url)}
              >
                {t('documents.export_download', { name: lastExport.info.filename })}
              </Button>
            )}
            <ExportChecks info={lastExport.info} />
            {lastExport.info.key_file && (
              <Caption1>{t('images.key_file_note', { name: lastExport.info.key_file })}</Caption1>
            )}
            {lastExport.info.key_file && !lastExport.info.saved_to && (
              <Button
                size="small"
                icon={<ArrowDownloadRegular />}
                onClick={() =>
                  triggerDownload(
                    `/api/documents/${item.id}/exports/${encodeURIComponent(
                      lastExport.info.key_file ?? '',
                    )}`,
                  )
                }
              >
                {t('documents.export_download', { name: lastExport.info.key_file })}
              </Button>
            )}
            {lastExport.info.note_file && !lastExport.info.saved_to && (
              <Button
                size="small"
                icon={<ArrowDownloadRegular />}
                onClick={() =>
                  triggerDownload(
                    `/api/documents/${item.id}/exports/${encodeURIComponent(
                      lastExport.info.note_file ?? '',
                    )}`,
                  )
                }
              >
                {t('documents.export_download', { name: lastExport.info.note_file })}
              </Button>
            )}
          </>
        )}
      </Card>
    </div>
  );
}
