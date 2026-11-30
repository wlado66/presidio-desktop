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
  ArrowRedoRegular,
  ArrowUndoRegular,
  DeleteRegular,
  DocumentLockRegular,
  DocumentRegular,
  FolderOpenRegular,
  ShieldCheckmarkRegular,
} from '@fluentui/react-icons';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  ApiError,
  api,
  documentsApi,
  triggerDownload,
  usesEncryption,
  waitForJob,
  type DocumentsInfo,
  type ExportInfo,
  type WorkItem,
  type WorkItemSummary,
} from '../api/client';
import { DetectionTable, type DetectionRow } from '../components/DetectionTable';
import { ExportChecks } from '../components/ExportChecks';
import { NoteEditor, noteForExport, useNoteOptions } from '../components/NoteEditor';
import { PageRegions } from '../components/PageRegions';
import { ReviewMenu, type MenuTarget } from '../components/ReviewMenu';
import { SegmentReview } from '../components/SegmentReview';
import { pickFiles, pickFolder, useDesktop } from '../desktop';
import { useUndoRedo, useUndoShortcuts } from '../history';
import { useEntities, useProfiles } from '../hooks';
import {
  QUICK_TYPES,
  diffSegments,
  editAdd,
  editApplyAll,
  editChangeType,
  editInclude,
  editRegions,
  editRemove,
  editRemoveAll,
  editResize,
  type ReviewEdit,
  type Snapshot,
} from '../review';

/** Formaty z podglądem stron, na których można zaznaczać prostokąty. */
const PAGE_FORMATS = ['.pdf', '.png', '.jpg', '.jpeg', '.tif', '.tiff', '.bmp'];

const extensionOf = (name: string) => name.slice(name.lastIndexOf('.')).toLowerCase();

function snapshotOf(item: WorkItem): Snapshot {
  return {
    detections: Object.fromEntries(item.segments.map((s) => [s.id, s.detections])),
    regions: item.regions ?? [],
  };
}

function withSnapshot(item: WorkItem, snap: Snapshot): WorkItem {
  return {
    ...item,
    regions: snap.regions,
    segments: item.segments.map((s) =>
      snap.detections[s.id] === s.detections ? s : { ...s, detections: snap.detections[s.id] },
    ),
  };
}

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
  const [menu, setMenu] = useState<{ segmentId: string; target: MenuTarget } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const history = useUndoRedo<Snapshot>();
  const { note, setNote, persist } = useNoteOptions();
  const fileInput = useRef<HTMLInputElement>(null);
  // Bieżący stan pliku (bez czekania na render) i kolejka zapisów przeglądu: szybkie
  // klikanie checkboxów nie gubi zmian, a przełączenie pliku i eksport czekają na zapis.
  const itemRef = useRef<WorkItem | null>(null);
  const saves = useRef<Promise<unknown>>(Promise.resolve());

  const showItem = useCallback((next: WorkItem | null) => {
    itemRef.current = next;
    setItem(next);
  }, []);

  const queueSave = useCallback(<T,>(save: () => Promise<T>): Promise<T> => {
    const run = saves.current.then(save, save);
    saves.current = run.catch(() => undefined);
    return run;
  }, []);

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

  const resetHistory = history.reset;
  useEffect(() => {
    setLastExport(null);
    setShowAll(false);
    setMenu(null);
    setNotice(null);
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
        if (full.profile_id) setProfileId(full.profile_id);
      }, fail);
    return () => {
      current = false;
    };
  }, [selectedId, fail, showItem, resetHistory]);

  const profile = profiles.find((p) => p.id === profileId) ?? null;
  const entities = useEntities(profile?.language ?? 'pl');
  const entityOptions = useMemo(
    () => Array.from(new Set([...QUICK_TYPES, 'LOCATION', 'ORGANIZATION', ...entities])),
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
      showItem(await documentsApi.get(item.id));
      history.reset(); // nowa analiza: wcześniejszych ręcznych zmian nie da się cofnąć
      await reload();
    } catch (e) {
      fail(e);
    } finally {
      setBusy(null);
      setProgress(null);
    }
  };

  /** Zapis stanu przeglądu: od razu w interfejsie, w tle na serwerze (kolejka zapisów). */
  const saveReview = async (
    next: Snapshot,
    action: ReviewEdit['action'],
    changed: string[],
    regionsChanged: boolean,
  ) => {
    const current = itemRef.current;
    if (!current) return;
    showItem(withSnapshot(current, next));
    setLastExport(null);
    try {
      await queueSave(() =>
        documentsApi.review(
          current.id,
          action,
          changed.map((id) => ({ segment_id: id, detections: next.detections[id] })),
          regionsChanged ? next.regions : null,
        ),
      );
      await reload();
    } catch (e) {
      fail(e);
    }
  };

  const apply = (edit: ReviewEdit | null) => {
    const current = itemRef.current;
    if (!current || !edit) return;
    history.record(snapshotOf(current));
    void saveReview(edit.next, edit.action, edit.changed, Boolean(edit.regionsChanged));
  };

  const step = (direction: 'undo' | 'redo') => {
    const current = itemRef.current;
    if (!current || busy) return;
    const now = snapshotOf(current);
    const target = direction === 'undo' ? history.undo(now) : history.redo(now);
    if (!target) return;
    setMenu(null);
    void saveReview(target, direction, diffSegments(now, target), target.regions !== now.regions);
  };
  const undo = () => step('undo');
  const redo = () => step('redo');
  useUndoShortcuts(undo, redo, item?.status === 'review');

  const snapshot = item ? snapshotOf(item) : null;
  const texts = useMemo(
    () => Object.fromEntries((item?.segments ?? []).map((s) => [s.id, s.text])),
    [item?.segments],
  );

  const addToProfile = async (phrase: string, list: 'allow' | 'deny') => {
    if (!profile || !phrase) return;
    setError(null);
    if (profile.builtin) {
      setNotice(t('review.profile_builtin', { profile: profile.name }));
      return;
    }
    try {
      await api.addPhrase(profile.id, list, phrase);
      setNotice(t(`review.profile_added_${list}`, { phrase, profile: profile.name }));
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
      // 409: kontrola OCR dopisała wykrycia do przeglądu – pokaż je od razu
      if (e instanceof ApiError && e.status === 409) {
        showItem(await documentsApi.get(item.id).catch(() => item));
      }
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
  const rows: DetectionRow[] =
    item?.segments.flatMap((segment, segIndex) =>
      segment.detections.map((d, index) => ({
        key: `${segIndex}:${index}`,
        detection: d,
        text: segment.text.slice(d.start, d.end),
        location: segment.location,
      })),
    ) ?? [];
  const rowTarget = (key: string) => {
    const [segIndex, index] = key.split(':').map(Number);
    return { segmentId: item?.segments[segIndex]?.id ?? '', index };
  };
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
                    <ExportChecks info={lastExport.info} />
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
                      ? `${t('text.review_warning')} ${t('review.export_only_selected')}`
                      : t('documents.no_detections')}
                  </MessageBarBody>
                </MessageBar>
                {rows.length > 0 && (
                  <DetectionTable
                    rows={rows}
                    showLocation
                    disabled={!!busy}
                    onToggle={(key, included) =>
                      snapshot && apply(editInclude(snapshot, included, rowTarget(key)))
                    }
                    onSetAll={(included, entityType) =>
                      snapshot && apply(editInclude(snapshot, included, { entityType }))
                    }
                    onRemove={(key) => {
                      const { segmentId, index } = rowTarget(key);
                      if (snapshot) apply(editRemove(snapshot, segmentId, index));
                    }}
                  />
                )}
                <Caption1>{t('review.manual_hint2')}</Caption1>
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
                {notice && (
                  <MessageBar intent="success" layout="multiline">
                    <MessageBarBody>{notice}</MessageBarBody>
                  </MessageBar>
                )}
                {snapshot && PAGE_FORMATS.includes(extensionOf(item.filename)) && (
                  <PageRegions
                    itemId={item.id}
                    detections={snapshot.detections}
                    regions={snapshot.regions}
                    disabled={!!busy}
                    onAddRegion={(r) =>
                      apply(editRegions(snapshot, [...snapshot.regions, r], true))
                    }
                    onRemoveRegion={(i) =>
                      apply(
                        editRegions(
                          snapshot,
                          snapshot.regions.filter((_, k) => k !== i),
                          false,
                        ),
                      )
                    }
                    onRemoveDetection={(segmentId, i) => apply(editRemove(snapshot, segmentId, i))}
                  />
                )}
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
                    onSelectionMenu={(start, end, x, y) =>
                      setMenu({
                        segmentId: segment.id,
                        target: { kind: 'selection', start, end, x, y },
                      })
                    }
                    onDetectionMenu={(index, x, y) =>
                      setMenu({ segmentId: segment.id, target: { kind: 'detection', index, x, y } })
                    }
                  />
                ))}
                {menu && snapshot && (
                  <ReviewMenu
                    target={menu.target}
                    text={texts[menu.segmentId] ?? ''}
                    detections={snapshot.detections[menu.segmentId] ?? []}
                    entityOptions={entityOptions}
                    onClose={() => setMenu(null)}
                    onAdd={(start, end, entity, all) =>
                      apply(editAdd(snapshot, texts, menu.segmentId, start, end, entity, all))
                    }
                    onRemove={(i) => apply(editRemove(snapshot, menu.segmentId, i))}
                    onChangeType={(i, e) => apply(editChangeType(snapshot, menu.segmentId, i, e))}
                    onResize={(i, a, b) =>
                      apply(editResize(snapshot, texts, menu.segmentId, i, a, b))
                    }
                    onRemoveAll={(i) => apply(editRemoveAll(snapshot, texts, menu.segmentId, i))}
                    onApplyAll={(i) => apply(editApplyAll(snapshot, texts, menu.segmentId, i))}
                    onProfile={(phrase, list) => void addToProfile(phrase, list)}
                  />
                )}
              </>
            )}
          </div>
        )}
      </div>
    </section>
  );
}
