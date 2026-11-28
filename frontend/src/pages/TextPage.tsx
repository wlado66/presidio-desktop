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
  Spinner,
  Table,
  TableBody,
  TableCell,
  TableHeader,
  TableHeaderCell,
  TableRow,
  Textarea,
  Title2,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { CopyRegular, DeleteRegular, ShieldCheckmarkRegular } from '@fluentui/react-icons';
import { useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { ApiError, api, usesEncryption, type Detection } from '../api/client';
import { HighlightedText } from '../components/HighlightedText';
import { entityColor, entityLabel } from '../entities';
import { useEntities, useProfiles } from '../hooks';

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
  fragment: { wordBreak: 'break-word' },
  manual: { display: 'flex', flexWrap: 'wrap', gap: '8px', alignItems: 'flex-end' },
  swatch: {
    display: 'inline-block',
    width: '10px',
    height: '10px',
    borderRadius: '2px',
    marginRight: '6px',
  },
  details: { display: 'grid', gridTemplateColumns: 'auto 1fr', gap: '4px 12px' },
  rowSelected: { backgroundColor: tokens.colorNeutralBackground1Selected },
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
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    if (profileId === null && profiles.length) setProfileId(profiles[0].id);
  }, [profiles, profileId]);

  const profile = profiles.find((p) => p.id === profileId) ?? null;
  const entities = useEntities(profile?.language ?? 'pl');
  const stale = analyzedText !== null && analyzedText !== text;
  const selectedDetection = selected !== null ? detections[selected] : null;
  const manualOptions = useMemo(
    () => Array.from(new Set(['PERSON', 'LOCATION', 'ORGANIZATION', ...entities])),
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

  const removeDetection = (index: number) => {
    setDetections((list) => list.filter((_, i) => i !== index));
    setSelected(null);
    setResult(null);
  };

  const addManual = () => {
    const el = textareaRef.current;
    if (!el || el.selectionStart === el.selectionEnd) return;
    const start = el.selectionStart;
    const end = el.selectionEnd;
    setDetections((list) => [
      ...list,
      {
        entity_type: manualEntity,
        start,
        end,
        score: 1,
        text: text.slice(start, end),
        manual: true,
      },
    ]);
    if (analyzedText === null) setAnalyzedText(text);
    setResult(null);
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
                  {detections.length ? t('text.review_warning') : t('text.none_found')}
                </MessageBarBody>
              </MessageBar>
              <HighlightedText
                text={analyzedText}
                detections={detections}
                selected={selected}
                onSelect={setSelected}
              />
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
            <>
              <Body1Strong>{t('text.detections', { count: detections.length })}</Body1Strong>
              <Table size="small" aria-label={t('text.detections', { count: detections.length })}>
                <TableHeader>
                  <TableRow>
                    <TableHeaderCell>{t('text.col_type')}</TableHeaderCell>
                    <TableHeaderCell>{t('text.col_text')}</TableHeaderCell>
                    <TableHeaderCell>{t('text.col_score')}</TableHeaderCell>
                    <TableHeaderCell />
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {detections.map((d, i) => (
                    <TableRow
                      key={`${d.start}-${d.end}-${d.entity_type}`}
                      className={selected === i ? styles.rowSelected : undefined}
                      onClick={() => setSelected(i)}
                    >
                      <TableCell>
                        <span
                          className={styles.swatch}
                          style={{ backgroundColor: entityColor(d.entity_type) }}
                        />
                        {entityLabel(t, d.entity_type)}{' '}
                        {d.manual && (
                          <Badge size="small" appearance="tint">
                            {t('text.manual')}
                          </Badge>
                        )}
                      </TableCell>
                      <TableCell className={styles.fragment}>
                        {(analyzedText ?? text).slice(d.start, d.end)}
                      </TableCell>
                      <TableCell>{Math.round(d.score * 100)}%</TableCell>
                      <TableCell>
                        <Button
                          size="small"
                          appearance="subtle"
                          icon={<DeleteRegular />}
                          aria-label={t('text.remove')}
                          title={t('text.remove')}
                          onClick={(e) => {
                            e.stopPropagation();
                            removeDetection(i);
                          }}
                        />
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </>
          )}
        </div>
      </div>
    </section>
  );
}
