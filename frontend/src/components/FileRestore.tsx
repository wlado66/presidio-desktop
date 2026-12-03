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
import { ArrowDownloadRegular, DocumentRegular, LockOpenRegular } from '@fluentui/react-icons';
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { deanonymizeApi, triggerDownload, type RestoredFile } from '../api/client';
import { pickFolder, useDesktop } from '../desktop';

/** Formaty, w których szyfrogram jest w tekście pliku (odszyfrowanie na miejscu). */
const TEXT_FORMATS = ['.docx', '.xlsx', '.txt', '.csv'];
/** PDF i obrazy: zaszyfrowane obszary są w osobnym pliku `_szyfrogram.json`. */
const SEALED_FORMATS = ['.pdf', '.jpg', '.jpeg', '.png', '.tif', '.tiff', '.bmp'];
const ACCEPT = [...TEXT_FORMATS, ...SEALED_FORMATS].join(',');

export function needsCipherFile(name: string): boolean {
  const dot = name.lastIndexOf('.');
  return dot >= 0 && SEALED_FORMATS.includes(name.slice(dot).toLowerCase());
}

const useStyles = makeStyles({
  wrap: { display: 'grid', gap: '12px' },
  row: { display: 'flex', flexWrap: 'wrap', gap: '12px', alignItems: 'flex-end' },
});

function FilePick({
  label,
  hint,
  accept,
  icon,
  file,
  onChange,
  disabled,
}: {
  label: string;
  hint?: string;
  accept: string;
  icon: JSX.Element;
  file: File | null;
  onChange: (f: File | null) => void;
  disabled?: boolean;
}) {
  const { t } = useTranslation();
  const input = useRef<HTMLInputElement>(null);
  return (
    <Field label={label} hint={hint}>
      <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
        <Button icon={icon} disabled={disabled} onClick={() => input.current?.click()}>
          {t('deanonymize.file_choose')}
        </Button>
        <Caption1>{file?.name ?? t('deanonymize.file_none')}</Caption1>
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
 * Deanonimizacja pliku wyeksportowanego z operatorem „Szyfrowanie (odwracalne)”:
 * DOCX/XLSX/TXT/CSV + klucz (odszyfrowanie na miejscu), PDF i obrazy + plik
 * `_szyfrogram.json` + klucz. Wynik zawiera dane osobowe, więc aplikacja go nie
 * przechowuje: zapis w wybranym folderze albo pobranie.
 */
export function FileRestore({ allowed }: { allowed: boolean }) {
  const styles = useStyles();
  const { t } = useTranslation();
  const desktop = useDesktop();
  const [file, setFile] = useState<File | null>(null);
  const [data, setData] = useState<File | null>(null);
  const [key, setKey] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<RestoredFile | null>(null);

  useEffect(
    () => () => {
      if (result?.url) URL.revokeObjectURL(result.url);
    },
    [result],
  );

  const sealed = !!file && needsCipherFile(file.name);
  const ready = !!file && (!sealed || !!data) && !!key;

  const run = async () => {
    if (!file || (sealed && !data)) return;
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
      const restored = await deanonymizeApi.restoreFile(file, sealed ? data : null, key, targetDir);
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
      <Body1Strong>{t('deanonymize.file_title')}</Body1Strong>
      <Caption1>{t('deanonymize.file_intro')}</Caption1>
      <div className={styles.row}>
        <FilePick
          label={t('deanonymize.file_file')}
          accept={ACCEPT}
          icon={<DocumentRegular />}
          file={file}
          onChange={(f) => {
            setFile(f);
            setResult(null);
          }}
          disabled={!allowed}
        />
        <FilePick
          label={t('deanonymize.file_data')}
          hint={t('deanonymize.file_data_hint')}
          accept=".json"
          icon={<DocumentRegular />}
          file={data}
          onChange={setData}
          disabled={!allowed || (!!file && !sealed)}
        />
      </div>
      <div className={styles.row}>
        <Field label={t('deanonymize.file_key')} hint={t('deanonymize.key_hint')}>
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
          disabled={!allowed || busy || !ready}
          onClick={() => void run()}
        >
          {t('deanonymize.file_run')}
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
            {t(sealed ? 'deanonymize.file_done_areas' : 'deanonymize.file_done_values', {
              count: result.restored,
            })}{' '}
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
      <Caption1>{t('deanonymize.file_no_store')}</Caption1>
    </div>
  );
}
