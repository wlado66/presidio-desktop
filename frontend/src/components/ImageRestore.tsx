import {
  Body1Strong,
  Button,
  Caption1,
  Field,
  Input,
  MessageBar,
  MessageBarBody,
  makeStyles,
} from '@fluentui/react-components';
import {
  ArrowDownloadRegular,
  DocumentRegular,
  ImageRegular,
  LockOpenRegular,
} from '@fluentui/react-icons';
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { deanonymizeApi, triggerDownload, type RestoredImage } from '../api/client';
import { pickFolder, useDesktop } from '../desktop';

const IMAGE_ACCEPT = '.jpg,.jpeg,.png,.tif,.tiff,.bmp';

const useStyles = makeStyles({
  wrap: { display: 'grid', gap: '12px' },
  row: { display: 'flex', flexWrap: 'wrap', gap: '12px', alignItems: 'flex-end' },
});

function FilePick({
  label,
  accept,
  icon,
  file,
  onChange,
  disabled,
}: {
  label: string;
  accept: string;
  icon: JSX.Element;
  file: File | null;
  onChange: (f: File | null) => void;
  disabled?: boolean;
}) {
  const { t } = useTranslation();
  const input = useRef<HTMLInputElement>(null);
  return (
    <Field label={label}>
      <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
        <Button icon={icon} disabled={disabled} onClick={() => input.current?.click()}>
          {t('deanonymize.image_choose')}
        </Button>
        <Caption1>{file?.name ?? t('deanonymize.image_none')}</Caption1>
        <input
          ref={input}
          type="file"
          hidden
          accept={accept}
          aria-label={label}
          onChange={(e) => {
            onChange(e.target.files?.[0] ?? null);
            e.target.value = '';
          }}
        />
      </div>
    </Field>
  );
}

/**
 * Przywrócenie obszarów obrazu zaszyfrowanych przy eksporcie (operator „Szyfrowanie
 * (odwracalne)”): obraz + plik `_szyfrogram.json` + klucz. Wynik zawiera dane osobowe,
 * więc aplikacja go nie przechowuje: zapis w wybranym folderze albo pobranie.
 */
export function ImageRestore({ allowed }: { allowed: boolean }) {
  const styles = useStyles();
  const { t } = useTranslation();
  const desktop = useDesktop();
  const [image, setImage] = useState<File | null>(null);
  const [data, setData] = useState<File | null>(null);
  const [key, setKey] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<RestoredImage | null>(null);

  useEffect(
    () => () => {
      if (result?.url) URL.revokeObjectURL(result.url);
    },
    [result],
  );

  const run = async () => {
    if (!image || !data) return;
    setError(null);
    setResult(null);
    let targetDir: string | undefined;
    if (desktop) {
      const folder = await pickFolder();
      if (!folder) return;
      targetDir = folder;
    }
    setBusy(true);
    try {
      const restored = await deanonymizeApi.restoreImage(image, data, key, targetDir);
      setResult(restored);
      if (restored.url) triggerDownload(restored.url, restored.filename);
    } catch (e) {
      setError(t('common.error', { message: (e as Error).message }));
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className={styles.wrap}>
      <Body1Strong>{t('deanonymize.image_title')}</Body1Strong>
      <Caption1>{t('deanonymize.image_intro')}</Caption1>
      <div className={styles.row}>
        <FilePick
          label={t('deanonymize.image_file')}
          accept={IMAGE_ACCEPT}
          icon={<ImageRegular />}
          file={image}
          onChange={setImage}
          disabled={!allowed}
        />
        <FilePick
          label={t('deanonymize.image_data')}
          accept=".json"
          icon={<DocumentRegular />}
          file={data}
          onChange={setData}
          disabled={!allowed}
        />
      </div>
      <div className={styles.row}>
        <Field label={t('deanonymize.image_key')} hint={t('deanonymize.key_hint')}>
          <Input
            type="password"
            value={key}
            onChange={(_, d) => setKey(d.value)}
            disabled={!allowed}
            style={{ minWidth: 280 }}
          />
        </Field>
        <Button
          appearance="primary"
          icon={<LockOpenRegular />}
          disabled={!allowed || busy || !image || !data || !key}
          onClick={() => void run()}
        >
          {t('deanonymize.image_run')}
        </Button>
      </div>
      {error && (
        <MessageBar intent="error" layout="multiline">
          <MessageBarBody>{error}</MessageBarBody>
        </MessageBar>
      )}
      {result && (
        <MessageBar intent="success" layout="multiline">
          <MessageBarBody>
            {t('deanonymize.image_done', { count: result.restored })}{' '}
            {result.saved_to && t('documents.export_saved', { path: result.saved_to })}
          </MessageBarBody>
        </MessageBar>
      )}
      {result?.url && (
        <div>
          <Button
            size="small"
            icon={<ArrowDownloadRegular />}
            onClick={() => triggerDownload(result.url ?? '', result.filename)}
          >
            {t('documents.export_download', { name: result.filename })}
          </Button>
        </div>
      )}
      <Caption1>{t('deanonymize.image_no_store')}</Caption1>
    </div>
  );
}
