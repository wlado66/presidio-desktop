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
  Subtitle2,
  Table,
  TableBody,
  TableCell,
  TableHeader,
  TableHeaderCell,
  TableRow,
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
  EyeRegular,
  FolderOpenRegular,
  ShieldCheckmarkRegular,
  TableSearchRegular,
} from '@fluentui/react-icons';
import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  ApiError,
  TABLE_EXTENSIONS,
  api,
  documentsApi,
  tablesApi,
  triggerDownload,
  waitForJob,
  type ColumnRule,
  type ExportInfo,
  type Detection,
  type ManualAction,
  type OperatorConfig,
  type PhraseRule,
  type TablesView,
  type WorkItemSummary,
} from '../api/client';
import { ExportChecks } from '../components/ExportChecks';
import { NoteEditor, noteForExport, useNoteOptions } from '../components/NoteEditor';
import { OperatorEditor } from '../components/OperatorEditor';
import { ReviewMenu, type MenuTarget } from '../components/ReviewMenu';
import { entityColor, entityLabel } from '../entities';
import { useUndoRedo, useUndoShortcuts } from '../history';
import { QUICK_TYPES, findOccurrences, trimRange } from '../review';
import { pickFiles, pickFolder, useDesktop } from '../desktop';
import { useEntities, useProfiles } from '../hooks';

/** Wystąpienia ręcznych fraz w komórce jako wykrycia (do podświetlenia i menu). */
function phraseDetections(value: string, phrases: PhraseRule[]): Detection[] {
  const found: Detection[] = [];
  for (const p of [...phrases].sort((a, b) => b.text.length - a.text.length)) {
    for (const [start, end] of findOccurrences(value, p.text)) {
      if (found.some((d) => d.start < end && d.end > start)) continue;
      found.push({ entity_type: p.entity, start, end, score: 1, manual: true });
    }
  }
  return found.sort((a, b) => a.start - b.start);
}

function selectionIn(cell: HTMLElement): [number, number] | null {
  const sel = window.getSelection();
  if (!sel || sel.rangeCount === 0 || sel.isCollapsed) return null;
  const range = sel.getRangeAt(0);
  if (!cell.contains(range.startContainer) || !cell.contains(range.endContainer)) return null;
  const before = document.createRange();
  before.selectNodeContents(cell);
  before.setEnd(range.startContainer, range.startOffset);
  const start = before.toString().length;
  return [start, start + range.toString().length];
}

/** Komórka podglądu „przed” z podświetlonymi fragmentami oznaczonymi ręcznie. */
function PhraseCell({
  value,
  detections,
  onMenu,
}: {
  value: string;
  detections: Detection[];
  onMenu: (target: MenuTarget) => void;
}) {
  const parts: React.ReactNode[] = [];
  let pos = 0;
  detections.forEach((d, index) => {
    if (d.start > pos) parts.push(value.slice(pos, d.start));
    parts.push(
      <mark
        key={index}
        role="button"
        tabIndex={0}
        data-entity={d.entity_type}
        style={{ backgroundColor: entityColor(d.entity_type), color: '#1b1b1b', cursor: 'pointer' }}
        onClick={(e) => {
          e.stopPropagation();
          onMenu({ kind: 'detection', index, x: e.clientX, y: e.clientY });
        }}
      >
        {value.slice(d.start, d.end)}
      </mark>,
    );
    pos = d.end;
  });
  if (pos < value.length) parts.push(value.slice(pos));
  return (
    <span
      onContextMenu={(e) => {
        const r = selectionIn(e.currentTarget);
        if (!r || r[1] <= r[0]) return;
        e.preventDefault();
        onMenu({ kind: 'selection', start: r[0], end: r[1], x: e.clientX, y: e.clientY });
      }}
    >
      {parts}
    </span>
  );
}

const useStyles = makeStyles({
  page: { display: 'grid', gap: '16px', gridTemplateColumns: 'minmax(0, 1fr)' },
  row: { display: 'flex', flexWrap: 'wrap', gap: '12px', alignItems: 'flex-end' },
  trio: {
    display: 'grid',
    gap: '12px',
    gridTemplateColumns: 'repeat(auto-fit, minmax(min(240px, 100%), 1fr))',
  },
  scroll: { overflowX: 'auto', maxWidth: '100%' },
  cell: { whiteSpace: 'nowrap', maxWidth: '260px', overflow: 'hidden', textOverflow: 'ellipsis' },
  changed: { backgroundColor: tokens.colorPaletteYellowBackground1 },
  sheet: {
    display: 'grid',
    gap: '12px',
    padding: '12px',
    borderRadius: tokens.borderRadiusLarge,
    backgroundColor: tokens.colorNeutralBackground1,
  },
});

const NONE = '__none__';
const isTable = (name: string) => TABLE_EXTENSIONS.some((e) => name.toLowerCase().endsWith(e));

export function TablesPage() {
  const styles = useStyles();
  const { t } = useTranslation();
  const desktop = useDesktop();
  const { profiles } = useProfiles();
  const [items, setItems] = useState<WorkItemSummary[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [view, setView] = useState<TablesView | null>(null);
  const [profileId, setProfileId] = useState<number | null>(null);
  const [rules, setRules] = useState<ColumnRule[]>([]);
  const [after, setAfter] = useState<Record<number, string[][]>>({});
  const [encryptionKey, setEncryptionKey] = useState('');
  const [busy, setBusy] = useState<'analyze' | 'preview' | 'export' | null>(null);
  const [progress, setProgress] = useState<{ done: number; total: number } | null>(null);
  const [lastExport, setLastExport] = useState<{ info: ExportInfo; url: string } | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [phrases, setPhrases] = useState<PhraseRule[]>([]);
  const [menu, setMenu] = useState<{ value: string; target: MenuTarget } | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const history = useUndoRedo<PhraseRule[]>();
  const { note, setNote, persist } = useNoteOptions();
  const fileInput = useRef<HTMLInputElement>(null);

  const fail = useCallback(
    (e: unknown) =>
      setError(
        e instanceof ApiError && e.status === 503
          ? t('common.engine_not_ready')
          : t('common.error', { message: (e as Error).message }),
      ),
    [t],
  );

  const reload = useCallback(async () => {
    try {
      setItems((await documentsApi.list()).filter((i) => isTable(i.filename)));
    } catch (e) {
      fail(e);
    }
  }, [fail]);

  useEffect(() => {
    void reload();
  }, [reload]);

  useEffect(() => {
    if (profileId === null && profiles.length) setProfileId(profiles[0].id);
  }, [profiles, profileId]);

  const resetHistory = history.reset;
  const loadView = useCallback(
    async (id: string) => {
      try {
        const v = await tablesApi.get(id);
        setView(v);
        setRules(v.state?.rules ?? []);
        setPhrases(v.state?.phrases ?? []);
        setMenu(null);
        resetHistory();
        if (v.state?.profile_id) setProfileId(v.state.profile_id);
        setAfter({});
      } catch (e) {
        fail(e);
      }
    },
    [fail, resetHistory],
  );

  useEffect(() => {
    setLastExport(null);
    if (selectedId) void loadView(selectedId);
    else setView(null);
  }, [selectedId, loadView]);

  const profile = profiles.find((p) => p.id === profileId) ?? null;
  const entities = useEntities(profile?.language ?? 'pl');
  const entityOptions = useMemo(
    () => Array.from(new Set(['PERSON', 'LOCATION', 'ORGANIZATION', ...entities])),
    [entities],
  );
  const summary = items.find((i) => i.id === selectedId) ?? null;
  const needsKey = rules.some((r) => r.operator.type === 'encrypt');

  const open = async (files?: File[]) => {
    setError(null);
    try {
      let created: WorkItemSummary[] = [];
      if (files) created = await documentsApi.upload(files);
      else if (desktop) {
        for (const path of await pickFiles()) created.push(await documentsApi.openPath(path));
      } else {
        fileInput.current?.click();
        return;
      }
      await reload();
      const first = created.find((c) => isTable(c.filename));
      if (first) setSelectedId(first.id);
      else if (created.length) setError(t('tables.only_tables'));
    } catch (e) {
      fail(e);
    }
  };

  const analyze = async () => {
    if (!selectedId || !profile) return;
    setError(null);
    setBusy('analyze');
    setProgress({ done: 0, total: 0 });
    try {
      const job = await tablesApi.analyze(selectedId, profile.id);
      const final = await waitForJob(job.id, (j) =>
        setProgress({ done: j.progress, total: j.total }),
      );
      if (final.status === 'error') throw new Error(final.message ?? '');
      await loadView(selectedId);
    } catch (e) {
      fail(e);
    } finally {
      setBusy(null);
      setProgress(null);
    }
  };

  const updateRules = (next: ColumnRule[]) => {
    setRules(next);
    setAfter({});
    setLastExport(null);
    if (selectedId) tablesApi.saveRules(selectedId, next).catch(fail);
  };

  const setColumn = (table: number, column: number, entity: string | null, op?: OperatorConfig) => {
    const others = rules.filter((r) => !(r.table === table && r.column === column));
    if (entity === null) return updateRules(others);
    const current = rules.find((r) => r.table === table && r.column === column);
    const operator = op ??
      current?.operator ??
      profile?.operators[entity] ??
      profile?.default_operator ?? { type: 'replace', params: {} };
    updateRules(
      [...others, { table, column, entity, operator }].sort(
        (a, b) => a.table - b.table || a.column - b.column,
      ),
    );
  };

  const preview = async () => {
    if (!selectedId) return;
    setError(null);
    setBusy('preview');
    try {
      const resp = await tablesApi.preview(selectedId, rules, encryptionKey, phrases);
      setAfter(Object.fromEntries(resp.tables.map((tb) => [tb.index, tb.rows])));
    } catch (e) {
      fail(e);
    } finally {
      setBusy(null);
    }
  };

  const exportFile = async () => {
    if (!selectedId) return;
    setError(null);
    let targetDir: string | undefined;
    if (desktop) {
      const folder = await pickFolder();
      if (!folder) return;
      targetDir = folder;
    }
    setBusy('export');
    try {
      const resp = await tablesApi.export(selectedId, rules, {
        encryptionKey,
        targetDir,
        note: noteForExport(note),
        phrases,
      });
      void persist(note);
      setLastExport({ info: resp.export, url: resp.download_url });
      if (!targetDir) triggerDownload(resp.download_url);
    } catch (e) {
      fail(e);
    } finally {
      setBusy(null);
    }
  };

  const state = view?.state ?? null;
  const canExport = rules.length > 0 || phrases.length > 0;

  /** Zapis ręcznych fraz (cała lista) + wpis w dzienniku; podgląd „po” jest nieaktualny. */
  const savePhrases = async (next: PhraseRule[], action: ManualAction) => {
    if (!selectedId) return;
    setPhrases(next);
    setAfter({});
    setLastExport(null);
    try {
      await tablesApi.savePhrases(selectedId, action, next);
    } catch (e) {
      fail(e);
    }
  };

  const changePhrases = (next: PhraseRule[], action: ManualAction) => {
    history.record(phrases);
    void savePhrases(next, action);
  };

  const step = (direction: 'undo' | 'redo') => {
    const target = direction === 'undo' ? history.undo(phrases) : history.redo(phrases);
    if (target) void savePhrases(target, direction);
  };
  const undo = () => step('undo');
  const redo = () => step('redo');
  useUndoShortcuts(undo, redo, !!state);

  const phraseOperator = (entity: string): OperatorConfig =>
    profile?.operators[entity] ?? profile?.default_operator ?? { type: 'replace', params: {} };

  const addPhrase = (text: string, entity: string) => {
    const value = text.trim();
    if (!value) return;
    const others = phrases.filter((p) => p.text !== value);
    changePhrases(
      [...others, { text: value, entity, operator: phraseOperator(entity) }],
      'add_all',
    );
  };

  const phraseAt = (value: string, index: number) => {
    const d = phraseDetections(value, phrases)[index];
    return d ? phrases.find((p) => p.text === value.slice(d.start, d.end)) : undefined;
  };

  const addToProfile = async (phrase: string, list: 'allow' | 'deny') => {
    if (!profile || !phrase) return;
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

  return (
    <section className={styles.page}>
      <Title2 as="h1">{t('nav.tables')}</Title2>
      <MessageBar intent="info" layout="multiline">
        <MessageBarBody>{t('tables.intro')}</MessageBarBody>
      </MessageBar>

      <div className={styles.row}>
        <Button appearance="primary" icon={<FolderOpenRegular />} onClick={() => void open()}>
          {t('tables.open')}
        </Button>
        <input
          ref={fileInput}
          type="file"
          hidden
          accept={TABLE_EXTENSIONS.join(',')}
          aria-label={t('tables.open')}
          onChange={(e) => {
            void open(Array.from(e.target.files ?? []));
            e.target.value = '';
          }}
        />
        <Field label={t('tables.file')}>
          <Dropdown
            placeholder={t('tables.select_file')}
            value={summary?.filename ?? ''}
            selectedOptions={selectedId ? [selectedId] : []}
            onOptionSelect={(_, d) => setSelectedId(d.optionValue ?? null)}
            style={{ minWidth: 260 }}
          >
            {items.map((i) => (
              <Option key={i.id} value={i.id} text={i.filename}>
                {i.filename}
              </Option>
            ))}
          </Dropdown>
        </Field>
      </div>

      {error && (
        <MessageBar intent="error" layout="multiline">
          <MessageBarBody>{error}</MessageBarBody>
        </MessageBar>
      )}

      {summary && (
        <>
          <div className={styles.trio}>
            <Card>
              <CardHeader
                image={<DocumentLockRegular fontSize={24} />}
                header={<Body1Strong>{t('documents.original')}</Body1Strong>}
              />
              <Text>{summary.filename}</Text>
              <Caption1>{summary.source_path ?? t('documents.original_upload')}</Caption1>
            </Card>
            <Card>
              <CardHeader
                image={<DocumentRegular fontSize={24} />}
                header={<Body1Strong>{t('documents.working')}</Body1Strong>}
              />
              <Caption1>{t('documents.working_note')}</Caption1>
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
                    <Caption1>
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
                </>
              )}
            </Card>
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
            <Button
              appearance="primary"
              icon={<TableSearchRegular />}
              disabled={!!busy || !profile}
              onClick={() => void analyze()}
            >
              {t('tables.analyze')}
            </Button>
          </div>

          {progress && (
            <Field validationState="none" validationMessage={t('tables.analyzing')}>
              <ProgressBar value={progress.total ? progress.done / progress.total : undefined} />
            </Field>
          )}

          {state && (
            <>
              <MessageBar intent="warning" layout="multiline">
                <MessageBarBody>{t('tables.review_warning')}</MessageBarBody>
              </MessageBar>
              {state.tables.map((table) => {
                const before = table.preview;
                const changed = after[table.index];
                const mapped = new Set(
                  rules.filter((r) => r.table === table.index).map((r) => r.column),
                );
                return (
                  <div key={table.index} className={styles.sheet}>
                    <Subtitle2>
                      {t('tables.sheet', { name: table.sheet, rows: table.rows })}
                    </Subtitle2>
                    <div className={styles.scroll}>
                      <Table size="small" aria-label={t('tables.columns')}>
                        <TableHeader>
                          <TableRow>
                            <TableHeaderCell>{t('tables.col_column')}</TableHeaderCell>
                            <TableHeaderCell>{t('tables.col_detected')}</TableHeaderCell>
                            <TableHeaderCell>{t('tables.col_entity')}</TableHeaderCell>
                            <TableHeaderCell>{t('tables.col_operator')}</TableHeaderCell>
                          </TableRow>
                        </TableHeader>
                        <TableBody>
                          {table.columns.map((col) => {
                            const rule = rules.find(
                              (r) => r.table === table.index && r.column === col.index,
                            );
                            return (
                              <TableRow key={col.index}>
                                <TableCell>
                                  <Body1Strong>{col.name}</Body1Strong>
                                  <br />
                                  <Caption1>{t('tables.filled', { count: col.filled })}</Caption1>
                                </TableCell>
                                <TableCell>
                                  {col.entity ? (
                                    <Badge appearance="tint" color="brand">
                                      {col.entity}
                                      {col.source === 'header'
                                        ? ` · ${t('tables.from_header')}`
                                        : ` · ${Math.round(col.share * 100)}%`}
                                    </Badge>
                                  ) : (
                                    <Caption1>
                                      {col.source === 'header'
                                        ? t('tables.public_header')
                                        : t('tables.not_detected')}
                                    </Caption1>
                                  )}
                                </TableCell>
                                <TableCell>
                                  <Dropdown
                                    aria-label={t('tables.entity_for', { name: col.name })}
                                    value={rule?.entity ?? t('tables.no_anonymize')}
                                    selectedOptions={[rule?.entity ?? NONE]}
                                    onOptionSelect={(_, d) =>
                                      setColumn(
                                        table.index,
                                        col.index,
                                        d.optionValue === NONE ? null : (d.optionValue ?? null),
                                      )
                                    }
                                    style={{ minWidth: 200 }}
                                  >
                                    <Option value={NONE}>{t('tables.no_anonymize')}</Option>
                                    {entityOptions.map((e) => (
                                      <Option key={e} value={e}>
                                        {e}
                                      </Option>
                                    ))}
                                  </Dropdown>
                                </TableCell>
                                <TableCell>
                                  {rule ? (
                                    <OperatorEditor
                                      value={rule.operator}
                                      onChange={(op) =>
                                        setColumn(table.index, col.index, rule.entity, op)
                                      }
                                    />
                                  ) : (
                                    <Caption1>{t('tables.unchanged')}</Caption1>
                                  )}
                                </TableCell>
                              </TableRow>
                            );
                          })}
                        </TableBody>
                      </Table>
                    </div>

                    {before.length > 0 && (
                      <>
                        <Body1Strong>
                          {changed ? t('tables.preview_after') : t('tables.preview_before')}
                        </Body1Strong>
                        <div className={styles.scroll}>
                          <Table size="small" aria-label={t('tables.preview')}>
                            <TableHeader>
                              <TableRow>
                                {table.columns.map((c) => (
                                  <TableHeaderCell key={c.index}>{c.name}</TableHeaderCell>
                                ))}
                              </TableRow>
                            </TableHeader>
                            <TableBody>
                              {before.map((row, r) => (
                                <TableRow key={r}>
                                  {row.map((value, c) => {
                                    const shown = changed ? changed[r][c] : value;
                                    const diff = !!changed && shown !== value;
                                    return (
                                      <TableCell
                                        key={c}
                                        className={`${styles.cell} ${diff || (!changed && mapped.has(c) && value) ? styles.changed : ''}`}
                                        title={diff ? `${value} → ${shown}` : shown}
                                      >
                                        {changed ? (
                                          shown
                                        ) : (
                                          <PhraseCell
                                            value={value}
                                            detections={phraseDetections(value, phrases)}
                                            onMenu={(target) => setMenu({ value, target })}
                                          />
                                        )}
                                      </TableCell>
                                    );
                                  })}
                                </TableRow>
                              ))}
                            </TableBody>
                          </Table>
                        </div>
                      </>
                    )}
                  </div>
                );
              })}

              <Body1Strong>{t('tables.phrases')}</Body1Strong>
              <Caption1>{t('tables.phrases_hint')}</Caption1>
              <div className={styles.row}>
                {phrases.length === 0 && <Caption1>{t('tables.phrases_none')}</Caption1>}
                {phrases.map((p) => (
                  <Badge
                    key={p.text}
                    appearance="tint"
                    style={{ backgroundColor: entityColor(p.entity), color: '#1b1b1b' }}
                  >
                    {p.text} · {entityLabel(t, p.entity)}
                    <Button
                      size="small"
                      appearance="transparent"
                      icon={<DeleteRegular />}
                      aria-label={t('tables.phrase_remove', { text: p.text })}
                      onClick={() =>
                        changePhrases(
                          phrases.filter((x) => x.text !== p.text),
                          'remove',
                        )
                      }
                    />
                  </Badge>
                ))}
                <Button
                  size="small"
                  icon={<ArrowUndoRegular />}
                  disabled={!history.canUndo}
                  title={t('review.undo_hint')}
                  onClick={undo}
                >
                  {t('review.undo')}
                </Button>
                <Button
                  size="small"
                  icon={<ArrowRedoRegular />}
                  disabled={!history.canRedo}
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
              {menu && (
                <ReviewMenu
                  target={menu.target}
                  text={menu.value}
                  detections={phraseDetections(menu.value, phrases)}
                  entityOptions={Array.from(new Set([...QUICK_TYPES, ...entityOptions]))}
                  allOnly
                  onClose={() => setMenu(null)}
                  onAdd={(start, end, entity) => {
                    const [a, b] = trimRange(menu.value, start, end);
                    addPhrase(menu.value.slice(a, b), entity);
                  }}
                  onRemove={(i) => {
                    const p = phraseAt(menu.value, i);
                    if (p)
                      changePhrases(
                        phrases.filter((x) => x !== p),
                        'remove',
                      );
                  }}
                  onChangeType={(i, entity) => {
                    const p = phraseAt(menu.value, i);
                    if (p)
                      changePhrases(
                        phrases.map((x) =>
                          x === p ? { ...x, entity, operator: phraseOperator(entity) } : x,
                        ),
                        'change_type',
                      );
                  }}
                  onResize={(i, a, b) => {
                    const p = phraseAt(menu.value, i);
                    const text = menu.value.slice(a, b).trim();
                    if (p && text)
                      changePhrases(
                        phrases.map((x) => (x === p ? { ...x, text } : x)),
                        'resize',
                      );
                  }}
                  onProfile={(phrase, list) => void addToProfile(phrase, list)}
                />
              )}

              <Body1Strong>{t('note.title')}</Body1Strong>
              <NoteEditor value={note} onChange={setNote} />

              <div className={styles.row}>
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
                  icon={<EyeRegular />}
                  disabled={!!busy || !canExport || (needsKey && !encryptionKey)}
                  onClick={() => (Object.keys(after).length ? setAfter({}) : void preview())}
                >
                  {Object.keys(after).length ? t('tables.show_before') : t('tables.show_after')}
                </Button>
                <Button
                  appearance="primary"
                  icon={<ShieldCheckmarkRegular />}
                  disabled={!!busy || !canExport || (needsKey && !encryptionKey)}
                  onClick={() => void exportFile()}
                >
                  {busy === 'export' ? t('documents.exporting') : t('tables.export')}
                </Button>
              </div>
            </>
          )}
        </>
      )}
    </section>
  );
}
