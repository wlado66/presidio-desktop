import {
  Badge,
  Body1Strong,
  Button,
  Caption1,
  Card,
  CardHeader,
  Dropdown,
  Field,
  Input,
  MessageBar,
  MessageBarBody,
  Option,
  ProgressBar,
  Switch,
  Text,
  Title2,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import {
  ArrowDownloadRegular,
  CheckmarkCircleRegular,
  DeleteRegular,
  DocumentLockRegular,
  DocumentRegular,
  FolderOpenRegular,
  ShieldCheckmarkRegular,
  WarningRegular,
} from '@fluentui/react-icons';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  ApiError,
  documentsApi,
  triggerDownload,
  usesEncryption,
  waitForJob,
  type DocumentsInfo,
  type ExportInfo,
  type WorkItem,
  type WorkItemSummary,
} from '../api/client';
import { NoteEditor, noteForExport, useNoteOptions } from '../components/NoteEditor';
import { SegmentReview } from '../components/SegmentReview';
import { pickFiles, pickFolder, useDesktop } from '../desktop';
import { useEntities, useProfiles } from '../hooks';

const useStyles = makeStyles({
  page: { display: 'grid', gap: '16px', gridTemplateColumns: 'minmax(0, 1fr)' },
  drop: {
    display: 'flex',
    flexWrap: 'wrap',
    alignItems: 'center',
    gap: '12px',
    padding: '16px',
    borderRadius: tokens.borderRadiusLarge,
    border: `2px dashed ${tokens.colorNeutralStroke1}`,
    backgroundColor: tokens.colorNeutralBackground1,
  },
  dropActive: { border: `2px dashed ${tokens.colorBrandStroke1}` },
  layout: {
    display: 'grid',
    gap: '16px',
    gridTemplateColumns: 'minmax(220px, 300px) minmax(0, 1fr)',
    alignItems: 'start',
  },
  list: { display: 'grid', gap: '4px' },
  item: { justifyContent: 'flex-start', textAlign: 'left', height: 'auto', padding: '6px 10px' },
  detail: { display: 'grid', gap: '16px', gridTemplateColumns: 'minmax(0, 1fr)' },
  trio: {
    display: 'grid',
    gap: '12px',
    gridTemplateColumns: 'repeat(auto-fit, minmax(min(240px, 100%), 1fr))',
  },
  mono: { fontFamily: tokens.fontFamilyMonospace, wordBreak: 'break-all' },
  row: { display: 'flex', flexWrap: 'wrap', gap: '12px', alignItems: 'flex-end' },
  ok: { color: tokens.colorPaletteGreenForeground1 },
  warn: { color: tokens.colorPaletteRedForeground1 },
});

function formatDate(iso: string, lang: string) {
  return new Date(iso).toLocaleString(lang === 'pl' ? 'pl-PL' : 'en-GB');
}

export function DocumentsPage() {
  const styles = useStyles();
  const { t, i18n } = useTranslation();
  const desktop = useDesktop();
  const { profiles } = useProfiles();
  const [info, setInfo] = useState<DocumentsInfo | null>(null);
  const [items, setItems] = useState<WorkItemSummary[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [item, setItem] = useState<WorkItem | null>(null);
  const [profileId, setProfileId] = useState<number | null>(null);
  const [progress, setProgress] = useState<{ done: number; total: number } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [lastExport, setLastExport] = useState<{ info: ExportInfo; url: string } | null>(null);
  const [encryptionKey, setEncryptionKey] = useState('');
  const [showAll, setShowAll] = useState(false);
  const [dragging, setDragging] = useState(false);
  const { note, setNote, persist } = useNoteOptions();
  const fileInput = useRef<HTMLInputElement>(null);

  const fail = useCallback(
    (e: unknown) => {
      const message =
        e instanceof ApiError && e.status === 503
          ? t('common.engine_not_ready')
          : t('common.error', { message: (e as Error).message });
      setError(message);
    },
    [t],
  );

  const reload = useCallback(async () => {
    try {
      setItems(await documentsApi.list());
    } catch (e) {
      fail(e);
    }
  }, [fail]);

  useEffect(() => {
    void reload();
    documentsApi.info().then(setInfo, () => undefined);
  }, [reload]);

  useEffect(() => {
    if (profileId === null && profiles.length) setProfileId(profiles[0].id);
  }, [profiles, profileId]);

  useEffect(() => {
    setLastExport(null);
    setShowAll(false);
    if (!selectedId) {
      setItem(null);
      return;
    }
    documentsApi.get(selectedId).then((full) => {
      setItem(full);
      if (full.profile_id) setProfileId(full.profile_id);
    }, fail);
  }, [selectedId, fail]);

  const profile = profiles.find((p) => p.id === profileId) ?? null;
  const entities = useEntities(profile?.language ?? 'pl');
  const entityOptions = useMemo(
    () => Array.from(new Set(['PERSON', 'LOCATION', 'ORGANIZATION', ...entities])),
    [entities],
  );
  const summary = items.find((i) => i.id === selectedId) ?? null;

  const addItems = async (created: WorkItemSummary[]) => {
    await reload();
    if (created.length) setSelectedId(created[0].id);
  };

  const openFiles = async () => {
    setError(null);
    try {
      if (desktop) {
        const paths = await pickFiles();
        const created = [];
        for (const path of paths) created.push(await documentsApi.openPath(path));
        await addItems(created);
      } else {
        fileInput.current?.click();
      }
    } catch (e) {
      fail(e);
    }
  };

  const upload = async (files: File[]) => {
    if (!files.length) return;
    setError(null);
    try {
      await addItems(await documentsApi.upload(files));
    } catch (e) {
      fail(e);
    }
  };

  const analyze = async () => {
    if (!item || !profile) return;
    setError(null);
    setBusy('analyze');
    setProgress({ done: 0, total: item.segments.length });
    try {
      const job = await documentsApi.analyze(item.id, profile.id);
      const final = await waitForJob(job.id, (j) =>
        setProgress({ done: j.progress, total: j.total }),
      );
      if (final.status === 'error') throw new Error(final.message ?? '');
      setItem(await documentsApi.get(item.id));
      await reload();
    } catch (e) {
      fail(e);
    } finally {
      setBusy(null);
      setProgress(null);
    }
  };

  const updateSegment = async (
    segmentId: string,
    detections: WorkItem['segments'][0]['detections'],
  ) => {
    if (!item) return;
    setItem({
      ...item,
      segments: item.segments.map((s) => (s.id === segmentId ? { ...s, detections } : s)),
    });
    setLastExport(null);
    try {
      await documentsApi.setDetections(item.id, segmentId, detections);
      await reload();
    } catch (e) {
      fail(e);
    }
  };

  const exportFile = async () => {
    if (!item) return;
    setError(null);
    let targetDir: string | undefined;
    if (desktop) {
      const folder = await pickFolder();
      if (!folder) return;
      targetDir = folder;
    }
    setBusy('export');
    try {
      const resp = await documentsApi.export(item.id, {
        encryptionKey,
        targetDir,
        note: noteForExport(note),
      });
      void persist(note);
      setLastExport({ info: resp.export, url: resp.download_url });
      if (!targetDir) triggerDownload(resp.download_url);
      await reload();
    } catch (e) {
      fail(e);
    } finally {
      setBusy(null);
    }
  };

  const removeItem = async () => {
    if (!item || !window.confirm(t('documents.confirm_delete', { name: item.filename }))) return;
    try {
      await documentsApi.remove(item.id);
      setSelectedId(null);
      await reload();
    } catch (e) {
      fail(e);
    }
  };

  const withDetections = item?.segments.filter((s) => s.detections.length) ?? [];
  const visibleSegments = showAll ? (item?.segments ?? []) : withDetections;
  const needsKey = profile ? usesEncryption(profile) : false;
  const extensions = info?.extensions.join(', ') ?? '.docx, .xlsx, .txt, .csv';

  return (
    <section className={styles.page}>
      <Title2 as="h1">{t('nav.documents')}</Title2>

      <div
        className={`${styles.drop} ${dragging ? styles.dropActive : ''}`}
        onDragOver={(e) => {
          e.preventDefault();
          setDragging(true);
        }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => {
          e.preventDefault();
          setDragging(false);
          void upload(Array.from(e.dataTransfer.files));
        }}
      >
        <Button appearance="primary" icon={<FolderOpenRegular />} onClick={() => void openFiles()}>
          {t('documents.open')}
        </Button>
        <Text>{t('documents.drop', { ext: extensions })}</Text>
        <input
          ref={fileInput}
          type="file"
          multiple
          hidden
          accept={info?.extensions.join(',')}
          aria-label={t('documents.open')}
          onChange={(e) => {
            void upload(Array.from(e.target.files ?? []));
            e.target.value = '';
          }}
        />
      </div>

      {info && !info.ocr_available && (
        <MessageBar intent="warning" layout="multiline">
          <MessageBarBody>{t('documents.ocr_missing')}</MessageBarBody>
        </MessageBar>
      )}
      {error && (
        <MessageBar intent="error" layout="multiline">
          <MessageBarBody>{error}</MessageBarBody>
        </MessageBar>
      )}

      <div className={styles.layout}>
        <nav className={styles.list} aria-label={t('documents.list')}>
          <Body1Strong>{t('documents.list')}</Body1Strong>
          {items.length === 0 && <Caption1>{t('documents.empty')}</Caption1>}
          {items.map((i) => (
            <Button
              key={i.id}
              className={styles.item}
              icon={<DocumentRegular />}
              appearance={selectedId === i.id ? 'secondary' : 'subtle'}
              onClick={() => setSelectedId(i.id)}
            >
              <span style={{ display: 'grid' }}>
                <span>{i.filename}</span>
                <Caption1>
                  {t(`documents.status_${i.status}`)}
                  {i.status === 'review' ? ` · ${i.detections}` : ''}
                </Caption1>
              </span>
            </Button>
          ))}
        </nav>

        {!item || !summary ? (
          <Caption1>{t('documents.select_item')}</Caption1>
        ) : (
          <div className={styles.detail}>
            <div className={styles.trio}>
              <Card>
                <CardHeader
                  image={<DocumentLockRegular fontSize={24} />}
                  header={<Body1Strong>{t('documents.original')}</Body1Strong>}
                />
                <Caption1>{t('documents.original_note')}</Caption1>
                <Text>{item.filename}</Text>
                <Caption1>
                  {t('documents.original_path')}:{' '}
                  {item.source_path ?? t('documents.original_upload')}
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
                  {t('documents.expires', { date: formatDate(summary.expires_at, i18n.language) })}
                </Caption1>
                <Button size="small" icon={<DeleteRegular />} onClick={() => void removeItem()}>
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
                    <Caption1
                      className={lastExport.info.original_unchanged ? styles.ok : styles.warn}
                    >
                      {lastExport.info.original_unchanged ? (
                        <CheckmarkCircleRegular />
                      ) : (
                        <WarningRegular />
                      )}{' '}
                      {lastExport.info.original_unchanged
                        ? t('documents.verified_original')
                        : t('documents.original_changed')}
                    </Caption1>
                    <Caption1
                      className={lastExport.info.leaked_values === 0 ? styles.ok : styles.warn}
                    >
                      {lastExport.info.leaked_values === 0 ? (
                        <CheckmarkCircleRegular />
                      ) : (
                        <WarningRegular />
                      )}{' '}
                      {lastExport.info.leaked_values === 0
                        ? t('documents.no_leaks')
                        : t('documents.leaks', { count: lastExport.info.leaked_values })}
                    </Caption1>
                    {lastExport.info.note_added && (
                      <Caption1 className={lastExport.info.note_values ? styles.warn : styles.ok}>
                        {lastExport.info.note_values ? (
                          <WarningRegular />
                        ) : (
                          <CheckmarkCircleRegular />
                        )}{' '}
                        {lastExport.info.note_values
                          ? t('note.values_in_note', { count: lastExport.info.note_values })
                          : lastExport.info.note_file
                            ? t('note.added_file')
                            : t('note.added')}
                      </Caption1>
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

            {item.warnings.length > 0 && (
              <MessageBar intent="warning" layout="multiline">
                <MessageBarBody>
                  {t('documents.warnings')}
                  <ul>
                    {item.warnings.map((w) => (
                      <li key={w}>{w}</li>
                    ))}
                  </ul>
                </MessageBarBody>
              </MessageBar>
            )}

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
              <Button
                appearance="primary"
                disabled={!!busy || !profile}
                onClick={() => void analyze()}
              >
                {t('documents.analyze')}
              </Button>
              {needsKey && (
                <Field label={t('text.key')}>
                  <Input
                    type="password"
                    value={encryptionKey}
                    onChange={(_, d) => setEncryptionKey(d.value)}
                  />
                </Field>
              )}
              <Button
                icon={<ShieldCheckmarkRegular />}
                disabled={!!busy || item.status !== 'review' || (needsKey && !encryptionKey)}
                onClick={() => void exportFile()}
              >
                {busy === 'export' ? t('documents.exporting') : t('documents.export_button')}
              </Button>
            </div>

            <Body1Strong>{t('note.title')}</Body1Strong>
            <NoteEditor value={note} onChange={setNote} />

            {progress && (
              <Field
                validationState="none"
                validationMessage={t('documents.analyzing', {
                  done: progress.done,
                  total: progress.total,
                })}
              >
                <ProgressBar value={progress.total ? progress.done / progress.total : undefined} />
              </Field>
            )}

            {item.status === 'review' && (
              <>
                <MessageBar intent="info" layout="multiline">
                  <MessageBarBody>
                    {withDetections.length
                      ? t('text.review_warning')
                      : t('documents.no_detections')}
                  </MessageBarBody>
                </MessageBar>
                <div className={styles.row}>
                  <Body1Strong>
                    {t('documents.segments', { count: withDetections.length })}
                  </Body1Strong>
                  <Switch
                    label={t('documents.show_all')}
                    checked={showAll}
                    onChange={(_, d) => setShowAll(Boolean(d.checked))}
                  />
                  {item.exports.length > 0 && (
                    <Badge appearance="tint">
                      {item.exports.length}× {t('documents.export')}
                    </Badge>
                  )}
                </div>
                {visibleSegments.map((segment) => (
                  <SegmentReview
                    key={segment.id}
                    segment={segment}
                    entityOptions={entityOptions}
                    onChange={(detections) => void updateSegment(segment.id, detections)}
                  />
                ))}
              </>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
