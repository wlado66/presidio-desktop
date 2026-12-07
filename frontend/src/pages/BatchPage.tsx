import {
  Badge,
  Body1Strong,
  Button,
  Caption1,
  Dropdown,
  Field,
  Input,
  MessageBar,
  MessageBarBody,
  Option,
  ProgressBar,
  Table,
  TableBody,
  TableCell,
  TableHeader,
  TableHeaderCell,
  TableRow,
  Title2,
  makeStyles,
} from '@fluentui/react-components';
import { ArrowDownloadRegular, FolderOpenRegular, PlayRegular } from '@fluentui/react-icons';
import { useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  ApiError,
  documentsApi,
  triggerDownload,
  usesEncryption,
  waitForJob,
  type BatchRow,
  type Job,
} from '../api/client';
import { MaskingChooser, useMaskingOptions } from '../components/MaskingChooser';
import { NoteEditor, noteForExport, useNoteOptions } from '../components/NoteEditor';
import { pickFolder, useDesktop } from '../desktop';
import { useProfiles } from '../hooks';

const useStyles = makeStyles({
  page: { display: 'grid', gap: '16px', gridTemplateColumns: 'minmax(0, 1fr)', maxWidth: '1100px' },
  row: { display: 'flex', flexWrap: 'wrap', gap: '12px', alignItems: 'flex-end' },
  cell: { wordBreak: 'break-word' },
});

const STATUS_COLOR = { ok: 'success', check: 'warning', error: 'danger' } as const;

export function BatchPage() {
  const styles = useStyles();
  const { t } = useTranslation();
  const desktop = useDesktop();
  const { profiles } = useProfiles();
  const [profileId, setProfileId] = useState<number | null>(null);
  const [sourceDir, setSourceDir] = useState<string | null>(null);
  const [targetDir, setTargetDir] = useState<string | null>(null);
  const [files, setFiles] = useState<File[]>([]);
  const [encryptionKey, setEncryptionKey] = useState('');
  const [job, setJob] = useState<Job | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const { note, setNote, persist } = useNoteOptions();
  const { masking, setMasking } = useMaskingOptions();
  const fileInput = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (profileId === null && profiles.length) setProfileId(profiles[0].id);
  }, [profiles, profileId]);

  const profile = profiles.find((p) => p.id === profileId) ?? null;
  const needsKey = profile && masking.style === 'labels' ? usesEncryption(profile) : false;
  const ready = !!profile && (desktop ? !!sourceDir && !!targetDir : files.length > 0);

  const start = async () => {
    if (!profile) return;
    setError(null);
    setRunning(true);
    setJob(null);
    try {
      const itemIds = desktop ? [] : (await documentsApi.upload(files)).map((i) => i.id);
      const started = await documentsApi.batch({
        profile_id: profile.id,
        item_ids: itemIds,
        source_dir: desktop ? sourceDir : null,
        target_dir: desktop ? targetDir : null,
        encryption_key: (masking.style === 'labels' && encryptionKey) || null,
        note: noteForExport(note),
        masking,
      });
      void persist(note);
      const final = await waitForJob(started.id, setJob);
      if (final.status === 'error') throw new Error(final.message ?? '');
    } catch (e) {
      setError(
        e instanceof ApiError && e.status === 503
          ? t('common.engine_not_ready')
          : t('common.error', { message: (e as Error).message }),
      );
    } finally {
      setRunning(false);
    }
  };

  const result = job?.status === 'done' ? (job.result as Record<string, unknown>) : null;
  const rows = (result?.rows as BatchRow[] | undefined) ?? [];

  return (
    <section className={styles.page}>
      <Title2 as="h1">{t('nav.batch')}</Title2>
      <MessageBar intent="info" layout="multiline">
        <MessageBarBody>{t('batch.note')}</MessageBarBody>
      </MessageBar>
      {error && (
        <MessageBar intent="error" layout="multiline">
          <MessageBarBody>{error}</MessageBarBody>
        </MessageBar>
      )}

      <Body1Strong>{t('batch.source')}</Body1Strong>
      <div className={styles.row}>
        {desktop ? (
          <>
            <Button
              icon={<FolderOpenRegular />}
              onClick={() => void pickFolder().then((f) => f && setSourceDir(f))}
            >
              {t('batch.pick_folder')}
            </Button>
            {sourceDir && <Caption1>{t('batch.folder_selected', { path: sourceDir })}</Caption1>}
          </>
        ) : (
          <>
            <Button icon={<FolderOpenRegular />} onClick={() => fileInput.current?.click()}>
              {t('batch.pick_files')}
            </Button>
            <input
              ref={fileInput}
              type="file"
              multiple
              hidden
              accept=".docx,.xlsx,.txt,.csv"
              aria-label={t('batch.pick_files')}
              onChange={(e) => setFiles(Array.from(e.target.files ?? []))}
            />
            {files.length > 0 && (
              <Caption1>{t('batch.files_selected', { count: files.length })}</Caption1>
            )}
          </>
        )}
      </div>

      <Body1Strong>{t('batch.target')}</Body1Strong>
      <div className={styles.row}>
        {desktop ? (
          <>
            <Button
              icon={<FolderOpenRegular />}
              onClick={() => void pickFolder().then((f) => f && setTargetDir(f))}
            >
              {t('batch.target_folder')}
            </Button>
            {targetDir && <Caption1>{targetDir}</Caption1>}
          </>
        ) : (
          <Caption1>{t('batch.target_zip')}</Caption1>
        )}
      </div>

      <div className={styles.row}>
        <Field label={t('text.profile')}>
          <Dropdown
            value={profile?.name ?? ''}
            selectedOptions={profileId !== null ? [String(profileId)] : []}
            onOptionSelect={(_, d) => setProfileId(Number(d.optionValue))}
            style={{ minWidth: 240 }}
          >
            {profiles.map((p) => (
              <Option key={p.id} value={String(p.id)} text={p.name}>
                {p.name}
              </Option>
            ))}
          </Dropdown>
        </Field>
        {needsKey && (
          <Field label={t('text.key')}>
            <Input
              type="password"
              value={encryptionKey}
              onChange={(_, d) => setEncryptionKey(d.value)}
            />
          </Field>
        )}
      </div>

      <MaskingChooser value={masking} onChange={setMasking} />

      <Body1Strong>{t('note.title')}</Body1Strong>
      <NoteEditor value={note} onChange={setNote} />

      <div className={styles.row}>
        <Button
          appearance="primary"
          icon={<PlayRegular />}
          disabled={!ready || running || (needsKey && !encryptionKey)}
          onClick={() => void start()}
        >
          {t('batch.start')}
        </Button>
      </div>

      {job && job.status !== 'done' && job.status !== 'error' && (
        <Field
          validationState="none"
          validationMessage={t('batch.progress', { done: job.progress, total: job.total })}
        >
          <ProgressBar value={job.total ? job.progress / job.total : undefined} />
        </Field>
      )}

      {result && (
        <>
          <MessageBar
            intent={result.ok === result.files ? 'success' : 'warning'}
            layout="multiline"
          >
            <MessageBarBody>
              {t('batch.done', { ok: result.ok, files: result.files })}
            </MessageBarBody>
          </MessageBar>
          {typeof result.zip === 'string' && (
            <Button
              icon={<ArrowDownloadRegular />}
              onClick={() => triggerDownload(`/api/batch/${String(result.batch)}/download`)}
            >
              {t('batch.download_zip')}
            </Button>
          )}
          {typeof result.report_path === 'string' && (
            <Caption1>{t('batch.report_saved', { path: result.report_path })}</Caption1>
          )}
          <Table size="small">
            <TableHeader>
              <TableRow>
                <TableHeaderCell>{t('batch.col_file')}</TableHeaderCell>
                <TableHeaderCell>{t('batch.col_status')}</TableHeaderCell>
                <TableHeaderCell>{t('batch.col_count')}</TableHeaderCell>
                <TableHeaderCell>{t('batch.col_types')}</TableHeaderCell>
                <TableHeaderCell>{t('batch.col_notes')}</TableHeaderCell>
              </TableRow>
            </TableHeader>
            <TableBody>
              {rows.map((r, i) => (
                <TableRow key={`${r.plik}-${i}`}>
                  <TableCell className={styles.cell}>{r.plik}</TableCell>
                  <TableCell>
                    <Badge color={STATUS_COLOR[r.kod]} title={r.status}>
                      {t(`batch.status_${r.kod}`)}
                    </Badge>
                  </TableCell>
                  <TableCell>{r.wykrycia}</TableCell>
                  <TableCell className={styles.cell}>{r.typy}</TableCell>
                  <TableCell className={styles.cell}>{r.uwagi}</TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </>
      )}
    </section>
  );
}
