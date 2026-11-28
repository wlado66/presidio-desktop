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
  documentsApi,
  tablesApi,
  triggerDownload,
  waitForJob,
  type ColumnRule,
  type ExportInfo,
  type OperatorConfig,
  type TablesView,
  type WorkItemSummary,
} from '../api/client';
import { ExportChecks } from '../components/ExportChecks';
import { NoteEditor, noteForExport, useNoteOptions } from '../components/NoteEditor';
import { OperatorEditor } from '../components/OperatorEditor';
import { pickFiles, pickFolder, useDesktop } from '../desktop';
import { useEntities, useProfiles } from '../hooks';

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

  const loadView = useCallback(
    async (id: string) => {
      try {
        const v = await tablesApi.get(id);
        setView(v);
        setRules(v.state?.rules ?? []);
        if (v.state?.profile_id) setProfileId(v.state.profile_id);
        setAfter({});
      } catch (e) {
        fail(e);
      }
    },
    [fail],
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
      const resp = await tablesApi.preview(selectedId, rules, encryptionKey);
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
                                        {shown}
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
                  disabled={!!busy || !rules.length || (needsKey && !encryptionKey)}
                  onClick={() => (Object.keys(after).length ? setAfter({}) : void preview())}
                >
                  {Object.keys(after).length ? t('tables.show_before') : t('tables.show_after')}
                </Button>
                <Button
                  appearance="primary"
                  icon={<ShieldCheckmarkRegular />}
                  disabled={!!busy || !rules.length || (needsKey && !encryptionKey)}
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
