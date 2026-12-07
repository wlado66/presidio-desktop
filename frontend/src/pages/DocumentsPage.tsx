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
  Switch,
  Text,
  Title2,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import {
  ArrowRedoRegular,
  ArrowUndoRegular,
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
  type WorkItemSummary,
} from '../api/client';
import { DetectionTable, type DetectionRow } from '../components/DetectionTable';
import { MaskingChooser, useMaskingOptions } from '../components/MaskingChooser';
import { NoteEditor, noteForExport, useNoteOptions } from '../components/NoteEditor';
import { PageRegions } from '../components/PageRegions';
import { ReviewMenu, type MenuTarget } from '../components/ReviewMenu';
import { SegmentReview } from '../components/SegmentReview';
import { WorkFileCards } from '../components/WorkFileCards';
import { pickFiles, pickFolder, useDesktop } from '../desktop';
import { useUndoShortcuts } from '../history';
import { useEntities, useProfiles } from '../hooks';
import {
  QUICK_TYPES,
  editAdd,
  editApplyAll,
  editChangeType,
  editInclude,
  editRegions,
  editRemove,
  editRemoveAll,
  editResize,
} from '../review';
import { useWorkReview } from '../workReview';

/** Formaty z podglądem stron, na których można zaznaczać prostokąty. */
const PAGE_FORMATS = ['.pdf', '.png', '.jpg', '.jpeg', '.tif', '.tiff', '.bmp'];

const extensionOf = (name: string) => name.slice(name.lastIndexOf('.')).toLowerCase();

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
});

export function DocumentsPage() {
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
  const [showAll, setShowAll] = useState(false);
  const [dragging, setDragging] = useState(false);
  const [menu, setMenu] = useState<{ segmentId: string; target: MenuTarget } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const { note, setNote, persist } = useNoteOptions();
  const { masking, setMasking } = useMaskingOptions();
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

  const { item, showItem, saves, history, apply, step, snapshot } = useWorkReview({
    fail,
    reload,
    onChange: () => setLastExport(null),
    busy: !!busy,
  });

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
  }, [selectedId, fail, showItem, resetHistory, saves]);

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

  const undo = () => step('undo', () => setMenu(null));
  const redo = () => step('redo', () => setMenu(null));
  useUndoShortcuts(undo, redo, item?.status === 'review');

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
        encryptionKey: masking.style === 'labels' ? encryptionKey : undefined,
        targetDir,
        note: noteForExport(note),
        masking,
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
  // Zacienienie nie używa operatorów profilu, więc nie potrzebuje klucza szyfrowania.
  const needsKey = profile && masking.style === 'labels' ? usesEncryption(profile) : false;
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
                disabled={!!busy || item.status !== 'review' || (needsKey && !encryptionKey)}
                onClick={() => void exportFile()}
              >
                {busy === 'export' ? t('documents.exporting') : t('documents.export_button')}
              </Button>
            </div>

            <MaskingChooser value={masking} onChange={setMasking} />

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
