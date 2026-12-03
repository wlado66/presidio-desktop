import {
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
  Spinner,
  Text,
  Title2,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import {
  ArrowRedoRegular,
  ArrowUndoRegular,
  FolderOpenRegular,
  ImageRegular,
  ShieldCheckmarkRegular,
} from '@fluentui/react-icons';
import { useCallback, useEffect, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  ApiError,
  documentsApi,
  triggerDownload,
  usesEncryption,
  waitForJob,
  type DocumentsInfo,
  type ExportInfo,
  type WorkItemSummary,
} from '../api/client';
import { DetectionTable, type DetectionRow } from '../components/DetectionTable';
import { NoteEditor, noteForExport, useNoteOptions } from '../components/NoteEditor';
import { PageRegions, type DetectionRef } from '../components/PageRegions';
import { WorkFileCards } from '../components/WorkFileCards';
import { pickFiles, pickFolder, useDesktop } from '../desktop';
import { useUndoShortcuts } from '../history';
import { useProfiles } from '../hooks';
import { editInclude, editRegions, editRemove } from '../review';
import { useWorkReview } from '../workReview';

/** Formaty ekranu „Obrazy” (obsługa w backendzie: ImageHandler, OCR Tesseract pol+eng). */
export const IMAGE_EXTENSIONS = ['.jpg', '.jpeg', '.png', '.tif', '.tiff', '.bmp'];

const isImage = (name: string) =>
  IMAGE_EXTENSIONS.includes(name.slice(name.lastIndexOf('.')).toLowerCase());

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
  row: { display: 'flex', flexWrap: 'wrap', gap: '12px', alignItems: 'flex-end' },
  compare: {
    display: 'grid',
    gap: '16px',
    gridTemplateColumns: 'repeat(auto-fit, minmax(min(320px, 100%), 1fr))',
    alignItems: 'start',
  },
  result: { display: 'grid', gap: '8px', alignContent: 'start' },
  resultImage: {
    display: 'block',
    width: '100%',
    height: 'auto',
    border: `1px solid ${tokens.colorNeutralStroke1}`,
    backgroundColor: '#fff',
  },
});

export function ImagesPage() {
  const styles = useStyles();
  const { t } = useTranslation();
  const desktop = useDesktop();
  const { profiles } = useProfiles();
  const [info, setInfo] = useState<DocumentsInfo | null>(null);
  const [items, setItems] = useState<WorkItemSummary[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [profileId, setProfileId] = useState<number | null>(null);
  const [progress, setProgress] = useState<{ done: number; total: number } | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [lastExport, setLastExport] = useState<{ info: ExportInfo; url: string } | null>(null);
  const [encryptionKey, setEncryptionKey] = useState('');
  const [dragging, setDragging] = useState(false);
  const [highlight, setHighlight] = useState<{ key: string; ref: DetectionRef } | null>(null);
  const [page, setPage] = useState(0);
  const [pageCount, setPageCount] = useState(0);
  const [version, setVersion] = useState(0);
  const [previewLoading, setPreviewLoading] = useState(true);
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
      setItems((await documentsApi.list()).filter((i) => isImage(i.filename)));
    } catch (e) {
      fail(e);
    }
  }, [fail]);

  const { item, showItem, saves, history, apply, step, snapshot } = useWorkReview({
    fail,
    reload,
    onChange: () => setLastExport(null),
    onSaved: () => setVersion((v) => v + 1),
    busy: !!busy,
  });

  useEffect(() => {
    void reload();
    documentsApi.info().then(setInfo, () => undefined);
  }, [reload]);

  useEffect(() => {
    if (profileId === null && profiles.length) setProfileId(profiles[0].id);
  }, [profiles, profileId]);

  const resetHistory = history.reset;
  useEffect(() => {
    setLastExport(null);
    setHighlight(null);
    setPage(0);
    setPageCount(0);
    resetHistory();
    if (!selectedId) {
      showItem(null);
      return;
    }
    let current = true;
    saves.current
      .then(() => documentsApi.get(selectedId))
      .then((full) => {
        if (!current) return;
        showItem(full);
        setVersion((v) => v + 1);
        if (full.profile_id) setProfileId(full.profile_id);
      }, fail);
    return () => {
      current = false;
    };
  }, [selectedId, fail, showItem, resetHistory, saves]);

  useEffect(() => setPreviewLoading(true), [selectedId, page, version]);

  const profile = profiles.find((p) => p.id === profileId) ?? null;
  const summary = items.find((i) => i.id === selectedId) ?? null;

  const addItems = async (created: WorkItemSummary[]) => {
    await reload();
    if (created.length) setSelectedId(created[0].id);
  };

  /** Tylko obrazy; inne pliki odrzucamy z komunikatem (dokumenty są na ekranie „Dokumenty”). */
  const onlyImages = <T,>(entries: T[], name: (e: T) => string): T[] => {
    const rejected = entries.filter((e) => !isImage(name(e)));
    if (rejected.length) {
      setError(t('images.unsupported', { names: rejected.map(name).join(', ') }));
    }
    return entries.filter((e) => isImage(name(e)));
  };

  const openFiles = async () => {
    setError(null);
    try {
      if (desktop) {
        const paths = onlyImages(await pickFiles('images'), (p) => p);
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
    setError(null);
    const images = onlyImages(files, (f) => f.name);
    if (!images.length) return;
    try {
      await addItems(await documentsApi.upload(images));
    } catch (e) {
      fail(e);
    }
  };

  const analyze = async () => {
    if (!item || !profile) return;
    setError(null);
    setBusy('analyze');
    setHighlight(null);
    setProgress({ done: 0, total: item.segments.length });
    try {
      const job = await documentsApi.analyze(item.id, profile.id);
      const final = await waitForJob(job.id, (j) =>
        setProgress({ done: j.progress, total: j.total }),
      );
      if (final.status === 'error') throw new Error(final.message ?? '');
      showItem(await documentsApi.get(item.id));
      setVersion((v) => v + 1);
      history.reset(); // nowa analiza: wcześniejszych ręcznych zmian nie da się cofnąć
      await reload();
    } catch (e) {
      fail(e);
    } finally {
      setBusy(null);
      setProgress(null);
    }
  };

  const undo = () => step('undo', () => setHighlight(null));
  const redo = () => step('redo', () => setHighlight(null));
  useUndoShortcuts(undo, redo, item?.status === 'review');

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
      await saves.current; // eksport dopiero po zapisaniu wyboru z przeglądu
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

  const rows: DetectionRow[] =
    item?.segments.flatMap((segment, segIndex) =>
      segment.detections.map((d, index) => ({
        key: `${segIndex}:${index}`,
        detection: d,
        text: segment.text.slice(d.start, d.end),
        location: segment.location,
      })),
    ) ?? [];
  const rowTarget = (key: string): DetectionRef => {
    const [segIndex, index] = key.split(':').map(Number);
    return { segmentId: item?.segments[segIndex]?.id ?? '', index };
  };
  const needsKey = profile ? usesEncryption(profile) : false;
  const reviewing = item?.status === 'review';

  return (
    <section className={styles.page}>
      <Title2 as="h1">{t('nav.images')}</Title2>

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
          {t('images.open')}
        </Button>
        <Text>{t('images.drop')}</Text>
        <input
          ref={fileInput}
          type="file"
          multiple
          hidden
          accept={IMAGE_EXTENSIONS.join(',')}
          aria-label={t('images.open')}
          onChange={(e) => {
            void upload(Array.from(e.target.files ?? []));
            e.target.value = '';
          }}
        />
      </div>

      {info && !info.ocr_available && (
        <MessageBar intent="warning" layout="multiline">
          <MessageBarBody>{t('images.ocr_missing')}</MessageBarBody>
        </MessageBar>
      )}
      {error && (
        <MessageBar intent="error" layout="multiline">
          <MessageBarBody>{error}</MessageBarBody>
        </MessageBar>
      )}

      <div className={styles.layout}>
        <nav className={styles.list} aria-label={t('images.list')}>
          <Body1Strong>{t('images.list')}</Body1Strong>
          {items.length === 0 && <Caption1>{t('images.empty')}</Caption1>}
          {items.map((i) => (
            <Button
              key={i.id}
              className={styles.item}
              icon={<ImageRegular />}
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
          <Caption1>{t('images.select_item')}</Caption1>
        ) : (
          <div className={styles.detail}>
            <WorkFileCards
              item={item}
              expiresAt={summary.expires_at}
              lastExport={lastExport}
              onDelete={() => void removeItem()}
            />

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
                disabled={!!busy || !reviewing || (needsKey && !encryptionKey)}
                onClick={() => void exportFile()}
              >
                {busy === 'export' ? t('documents.exporting') : t('images.export_button')}
              </Button>
            </div>

            {needsKey && (
              <MessageBar intent="info" layout="multiline">
                <MessageBarBody>{t('images.reversible_info')}</MessageBarBody>
              </MessageBar>
            )}

            {progress && (
              <Field
                validationState="none"
                validationMessage={t('images.analyzing', {
                  done: progress.done,
                  total: progress.total,
                })}
              >
                <ProgressBar value={progress.total ? progress.done / progress.total : undefined} />
              </Field>
            )}

            {reviewing && (
              <MessageBar intent="info" layout="multiline">
                <MessageBarBody>
                  {rows.length
                    ? `${t('text.review_warning')} ${t('images.review_hint')}`
                    : t('images.no_detections')}
                </MessageBarBody>
              </MessageBar>
            )}

            {snapshot && (
              <div className={styles.compare}>
                <PageRegions
                  itemId={item.id}
                  detections={snapshot.detections}
                  regions={snapshot.regions}
                  disabled={!!busy}
                  highlight={highlight?.ref ?? null}
                  page={page}
                  onPageChange={setPage}
                  onPagesLoaded={(p) => setPageCount(p.length)}
                  title={t('images.original_title')}
                  hint={t('images.original_hint')}
                  onAddRegion={(r) => apply(editRegions(snapshot, [...snapshot.regions, r], true))}
                  onRemoveRegion={(i) =>
                    apply(
                      editRegions(
                        snapshot,
                        snapshot.regions.filter((_, k) => k !== i),
                        false,
                      ),
                    )
                  }
                  onRemoveDetection={(segmentId, i) => {
                    setHighlight(null);
                    apply(editRemove(snapshot, segmentId, i));
                  }}
                />
                <div className={styles.result}>
                  <Body1Strong>{t('images.result_title')}</Body1Strong>
                  <Caption1>{t('images.result_hint')}</Caption1>
                  <Caption1>
                    {pageCount > 1
                      ? t('review.pages.page', { n: page + 1, total: pageCount })
                      : ' '}
                  </Caption1>
                  {previewLoading && <Spinner size="tiny" label={t('images.result_loading')} />}
                  {pageCount > 0 && (
                    <img
                      className={styles.resultImage}
                      src={documentsApi.pagePreviewUrl(item.id, page, version)}
                      alt={t('images.result_alt', { n: page + 1 })}
                      draggable={false}
                      onLoad={() => setPreviewLoading(false)}
                      onError={() => setPreviewLoading(false)}
                    />
                  )}
                </div>
              </div>
            )}

            {reviewing && (
              <>
                {rows.length > 0 && (
                  <DetectionTable
                    rows={rows}
                    showLocation={pageCount > 1}
                    disabled={!!busy}
                    selectedKey={highlight?.key ?? null}
                    onRowClick={(key) =>
                      setHighlight(highlight?.key === key ? null : { key, ref: rowTarget(key) })
                    }
                    onToggle={(key, included) =>
                      snapshot && apply(editInclude(snapshot, included, rowTarget(key)))
                    }
                    onSetAll={(included, entityType) =>
                      snapshot && apply(editInclude(snapshot, included, { entityType }))
                    }
                    onRemove={(key) => {
                      setHighlight(null);
                      const { segmentId, index } = rowTarget(key);
                      if (snapshot) apply(editRemove(snapshot, segmentId, index));
                    }}
                  />
                )}
                {rows.length > 0 && <Caption1>{t('images.row_hint')}</Caption1>}
                <div className={styles.row}>
                  <Button
                    size="small"
                    icon={<ArrowUndoRegular />}
                    disabled={!history.canUndo || !!busy}
                    title={t('review.undo_hint')}
                    onClick={undo}
                  >
                    {t('review.undo')}
                  </Button>
                  <Button
                    size="small"
                    icon={<ArrowRedoRegular />}
                    disabled={!history.canRedo || !!busy}
                    title={t('review.redo_hint')}
                    onClick={redo}
                  >
                    {t('review.redo')}
                  </Button>
                </div>
              </>
            )}

            <Body1Strong>{t('note.title')}</Body1Strong>
            <NoteEditor value={note} onChange={setNote} />
          </div>
        )}
      </div>
    </section>
  );
}
