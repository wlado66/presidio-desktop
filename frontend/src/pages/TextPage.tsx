import {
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
  Spinner,
  Textarea,
  Title2,
  makeStyles,
} from '@fluentui/react-components';
import {
  ArrowRedoRegular,
  ArrowUndoRegular,
  CopyRegular,
  ShieldCheckmarkRegular,
} from '@fluentui/react-icons';
import { useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ApiError, api, usesEncryption, type Detection } from '../api/client';
import { DetectionTable } from '../components/DetectionTable';
import { HighlightedText } from '../components/HighlightedText';
import { ReviewMenu, type MenuTarget } from '../components/ReviewMenu';
import { entityLabel } from '../entities';
import { useUndoRedo, useUndoShortcuts } from '../history';
import { useEntities, useProfiles } from '../hooks';
import {
  QUICK_TYPES,
  editAdd,
  editApplyAll,
  editChangeType,
  editInclude,
  editRemove,
  editRemoveAll,
  editResize,
  type ReviewEdit,
  type Snapshot,
} from '../review';

const SEG = 'text';

/** Typy wykryć różniących się między dwoma stanami (do dziennika cofnij/ponów). */
function changedTypes(a: Detection[], b: Detection[]): string[] {
  const key = (d: Detection) => `${d.start}:${d.end}:${d.entity_type}:${Boolean(d.excluded)}`;
  const ka = new Set(a.map(key));
  const kb = new Set(b.map(key));
  return [
    ...a.filter((d) => !kb.has(key(d))).map((d) => d.entity_type),
    ...b.filter((d) => !ka.has(key(d))).map((d) => d.entity_type),
  ];
}

const useStyles = makeStyles({
  page: { display: 'grid', gap: '16px', gridTemplateColumns: 'minmax(0, 1fr)' },
  toolbar: { display: 'flex', flexWrap: 'wrap', gap: '12px', alignItems: 'flex-end' },
  columns: {
    display: 'grid',
    gap: '16px',
    gridTemplateColumns: 'repeat(auto-fit, minmax(min(380px, 100%), 1fr))',
    alignItems: 'start',
  },
  column: { display: 'grid', gap: '12px', minWidth: 0, gridTemplateColumns: 'minmax(0, 1fr)' },
  manual: { display: 'flex', flexWrap: 'wrap', gap: '8px', alignItems: 'flex-end' },
  details: { display: 'grid', gridTemplateColumns: 'auto 1fr', gap: '4px 12px' },
});

export function TextPage() {
  const styles = useStyles();
  const { t } = useTranslation();
  const { profiles } = useProfiles();
  const [profileId, setProfileId] = useState<number | null>(null);
  const [text, setText] = useState('');
  const [analyzedText, setAnalyzedText] = useState<string | null>(null);
  const [detections, setDetections] = useState<Detection[]>([]);
  const [selected, setSelected] = useState<number | null>(null);
  const [result, setResult] = useState<string | null>(null);
  const [encryptionKey, setEncryptionKey] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [manualEntity, setManualEntity] = useState('PERSON');
  const [copied, setCopied] = useState(false);
  const [menu, setMenu] = useState<MenuTarget | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const history = useUndoRedo<Snapshot>();
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (profileId === null && profiles.length) setProfileId(profiles[0].id);
  }, [profiles, profileId]);

  const profile = profiles.find((p) => p.id === profileId) ?? null;
  const entities = useEntities(profile?.language ?? 'pl');
  const stale = analyzedText !== null && analyzedText !== text;
  const selectedDetection = selected !== null ? detections[selected] : null;
  const manualOptions = useMemo(
    () => Array.from(new Set([...QUICK_TYPES, 'LOCATION', 'ORGANIZATION', ...entities])),
    [entities],
  );

  const fail = (e: unknown) => {
    const message =
      e instanceof ApiError && e.status === 503
        ? t('common.engine_not_ready')
        : t('common.error', { message: (e as Error).message });
    setError(message);
  };

  const analyze = async () => {
    if (!profile) return;
    setBusy(true);
    setError(null);
    setResult(null);
    try {
      const resp = await api.analyze(text, profile.id);
      setDetections(resp.detections);
      setAnalyzedText(text);
      setSelected(null);
      setMenu(null);
      history.reset();
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };

  const anonymize = async () => {
    if (!profile) return;
    setBusy(true);
    setError(null);
    try {
      const resp = await api.anonymize(text, profile.id, detections, encryptionKey);
      setResult(resp.text);
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };

  const snapshot: Snapshot = { detections: { [SEG]: detections }, regions: [] };
  const texts = { [SEG]: analyzedText ?? text };

  /** Ręczna zmiana: historia (cofnij/ponów) i wpis w dzienniku (typy, bez treści). */
  const apply = (edit: ReviewEdit | null) => {
    if (!edit) return;
    history.record(snapshot);
    setDetections(edit.next.detections[SEG]);
    setSelected(null);
    setResult(null);
    if (analyzedText === null) setAnalyzedText(text);
    api.logManual(edit.action, edit.types).catch(() => undefined);
  };

  const step = (direction: 'undo' | 'redo') => {
    const target = direction === 'undo' ? history.undo(snapshot) : history.redo(snapshot);
    if (!target) return;
    const next = target.detections[SEG];
    api.logManual(direction, changedTypes(detections, next)).catch(() => undefined);
    setDetections(next);
    setSelected(null);
    setMenu(null);
    setResult(null);
  };
  const undo = () => step('undo');
  const redo = () => step('redo');
  useUndoShortcuts(undo, redo, analyzedText !== null && !stale);

  const addManual = () => {
    const el = textareaRef.current;
    if (!el || el.selectionStart === el.selectionEnd) return;
    const base = analyzedText === null ? { [SEG]: text } : texts;
    apply(editAdd(snapshot, base, SEG, el.selectionStart, el.selectionEnd, manualEntity, false));
  };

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

  const copyResult = async () => {
    if (result === null) return;
    try {
      await navigator.clipboard.writeText(result);
      setCopied(true);
      setTimeout(() => setCopied(false), 1500);
    } catch {
      // schowek niedostępny – użytkownik może zaznaczyć tekst ręcznie
    }
  };

  const needsKey = profile ? usesEncryption(profile) : false;

  return (
    <section className={styles.page}>
      <Title2 as="h1">{t('nav.text')}</Title2>

      <div className={styles.toolbar}>
        <Field label={t('text.profile')}>
          <Dropdown
            value={profile?.name ?? ''}
            selectedOptions={profileId !== null ? [String(profileId)] : []}
            onOptionSelect={(_, d) => {
              setProfileId(Number(d.optionValue));
              setResult(null);
            }}
            style={{ minWidth: 260 }}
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
              style={{ minWidth: 260 }}
            />
          </Field>
        )}
        <Button
          appearance="primary"
          disabled={!text.trim() || !profile || busy}
          onClick={() => void analyze()}
        >
          {t('text.analyze')}
        </Button>
        <Button
          icon={<ShieldCheckmarkRegular />}
          disabled={
            !profile || busy || stale || analyzedText === null || (needsKey && !encryptionKey)
          }
          onClick={() => void anonymize()}
        >
          {t('text.anonymize')}
        </Button>
        {busy && <Spinner size="tiny" />}
      </div>

      {error && (
        <MessageBar intent="error">
          <MessageBarBody>{error}</MessageBarBody>
        </MessageBar>
      )}
      {stale && (
        <MessageBar intent="warning" layout="multiline">
          <MessageBarBody>{t('text.stale')}</MessageBarBody>
        </MessageBar>
      )}
      {notice && (
        <MessageBar intent="success" layout="multiline">
          <MessageBarBody>{notice}</MessageBarBody>
        </MessageBar>
      )}

      <div className={styles.columns}>
        <div className={styles.column}>
          <Field label={t('text.source')}>
            <Textarea
              ref={textareaRef}
              value={text}
              onChange={(_, d) => {
                setText(d.value);
                setResult(null);
              }}
              placeholder={t('text.source_placeholder')}
              resize="vertical"
              textarea={{ style: { minHeight: 260 } }}
            />
          </Field>
          <div className={styles.manual}>
            <Field label={t('text.add_manual')} hint={t('text.add_manual_hint')}>
              <Dropdown
                value={entityLabel(t, manualEntity)}
                selectedOptions={[manualEntity]}
                onOptionSelect={(_, d) => setManualEntity(String(d.optionValue))}
                style={{ minWidth: 220 }}
              >
                {manualOptions.map((e) => (
                  <Option key={e} value={e} text={entityLabel(t, e)}>
                    {entityLabel(t, e)}
                  </Option>
                ))}
              </Dropdown>
            </Field>
            <Button disabled={stale || !text} onClick={addManual}>
              {t('text.add_manual_button')}
            </Button>
          </div>
          {result !== null && (
            <Card>
              <CardHeader
                header={<Body1Strong>{t('text.result')}</Body1Strong>}
                action={
                  <Button icon={<CopyRegular />} onClick={() => void copyResult()}>
                    {copied ? t('common.copied') : t('common.copy')}
                  </Button>
                }
              />
              <Textarea
                readOnly
                value={result}
                aria-label={t('text.result')}
                textarea={{ style: { minHeight: 160 } }}
              />
            </Card>
          )}
        </div>

        <div className={styles.column}>
          <Body1Strong>{t('text.preview')}</Body1Strong>
          {analyzedText === null ? (
            <Caption1>{t('text.preview_empty')}</Caption1>
          ) : (
            <>
              <MessageBar intent="info" layout="multiline">
                <MessageBarBody>
                  {detections.length ? t('text.review_warning') : t('text.none_found')}{' '}
                  {t('review.manual_hint2')}
                </MessageBarBody>
              </MessageBar>
              <div className={styles.manual}>
                <Button
                  size="small"
                  icon={<ArrowUndoRegular />}
                  disabled={!history.canUndo || stale}
                  title={t('review.undo_hint')}
                  onClick={undo}
                >
                  {t('review.undo')}
                </Button>
                <Button
                  size="small"
                  icon={<ArrowRedoRegular />}
                  disabled={!history.canRedo || stale}
                  title={t('review.redo_hint')}
                  onClick={redo}
                >
                  {t('review.redo')}
                </Button>
              </div>
              <HighlightedText
                text={analyzedText}
                detections={detections}
                selected={selected}
                onSelect={setSelected}
                onSelectionMenu={
                  stale
                    ? undefined
                    : (start, end, x, y) => setMenu({ kind: 'selection', start, end, x, y })
                }
                onDetectionMenu={
                  stale ? undefined : (index, x, y) => setMenu({ kind: 'detection', index, x, y })
                }
              />
              {menu && (
                <ReviewMenu
                  target={menu}
                  text={analyzedText}
                  detections={detections}
                  entityOptions={manualOptions}
                  onClose={() => setMenu(null)}
                  onAdd={(start, end, entity, all) =>
                    apply(editAdd(snapshot, texts, SEG, start, end, entity, all))
                  }
                  onRemove={(i) => apply(editRemove(snapshot, SEG, i))}
                  onChangeType={(i, e) => apply(editChangeType(snapshot, SEG, i, e))}
                  onResize={(i, a, b) => apply(editResize(snapshot, texts, SEG, i, a, b))}
                  onRemoveAll={(i) => apply(editRemoveAll(snapshot, texts, SEG, i))}
                  onApplyAll={(i) => apply(editApplyAll(snapshot, texts, SEG, i))}
                  onProfile={(phrase, list) => void addToProfile(phrase, list)}
                />
              )}
            </>
          )}

          {selectedDetection && (
            <Card>
              <CardHeader header={<Body1Strong>{t('text.details')}</Body1Strong>} />
              <div className={styles.details}>
                <Caption1>{t('text.col_type')}</Caption1>
                <span>{entityLabel(t, selectedDetection.entity_type)}</span>
                <Caption1>{t('text.col_score')}</Caption1>
                <span>{Math.round(selectedDetection.score * 100)}%</span>
                {selectedDetection.explanation && (
                  <>
                    <Caption1>{t('text.recognizer')}</Caption1>
                    <span>{selectedDetection.explanation.recognizer}</span>
                    {selectedDetection.explanation.pattern_name && (
                      <>
                        <Caption1>{t('text.pattern')}</Caption1>
                        <span>{selectedDetection.explanation.pattern_name}</span>
                      </>
                    )}
                    <Caption1>{t('text.original_score')}</Caption1>
                    <span>{Math.round(selectedDetection.explanation.original_score * 100)}%</span>
                    {selectedDetection.explanation.score_context_improvement > 0 && (
                      <>
                        <Caption1>{t('text.context_boost')}</Caption1>
                        <span>
                          +
                          {Math.round(
                            selectedDetection.explanation.score_context_improvement * 100,
                          )}
                          %
                        </span>
                        <Caption1>{t('text.context_word')}</Caption1>
                        <span>{selectedDetection.explanation.supportive_context_word}</span>
                      </>
                    )}
                    {selectedDetection.explanation.validation_result && (
                      <>
                        <Caption1>{t('text.checksum')}</Caption1>
                        <span>{t('text.checksum_ok')}</span>
                      </>
                    )}
                  </>
                )}
              </div>
            </Card>
          )}

          {detections.length > 0 && (
            <DetectionTable
              rows={detections.map((d, i) => ({
                key: String(i),
                detection: d,
                text: (analyzedText ?? text).slice(d.start, d.end),
              }))}
              selectedKey={selected !== null ? String(selected) : null}
              onRowClick={(key) => setSelected(Number(key))}
              onToggle={(key, included) =>
                apply(editInclude(snapshot, included, { segmentId: SEG, index: Number(key) }))
              }
              onSetAll={(included, entityType) =>
                apply(editInclude(snapshot, included, { entityType }))
              }
              onRemove={(key) => apply(editRemove(snapshot, SEG, Number(key)))}
            />
          )}
        </div>
      </div>
    </section>
  );
}
