import {
  Body1Strong,
  Button,
  Caption1,
  Checkbox,
  Dropdown,
  Field,
  Input,
  MessageBar,
  MessageBarBody,
  Option,
  Spinner,
  Switch,
  Textarea,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { AddRegular, DeleteRegular, DismissRegular, SaveRegular } from '@fluentui/react-icons';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  recognizersApi,
  type CustomRecognizerData,
  type Detection,
  type RecognizerPattern,
} from '../api/client';
import { HighlightedText } from './HighlightedText';

const useStyles = makeStyles({
  editor: {
    display: 'grid',
    gap: '16px',
    padding: '16px',
    borderRadius: tokens.borderRadiusLarge,
    border: `1px solid ${tokens.colorNeutralStroke1}`,
    backgroundColor: tokens.colorNeutralBackground2,
  },
  row: { display: 'flex', flexWrap: 'wrap', gap: '12px', alignItems: 'flex-end' },
  pattern: {
    display: 'grid',
    gridTemplateColumns: 'minmax(120px, 180px) minmax(200px, 1fr) 90px auto',
    gap: '8px',
    alignItems: 'end',
  },
  regex: { fontFamily: tokens.fontFamilyMonospace },
  results: { display: 'grid', gap: '4px' },
});

const lines = (v: string) =>
  v
    .split('\n')
    .map((s) => s.trim())
    .filter(Boolean);

/** Słowa kontekstowe: po przecinku lub w osobnych wierszach. */
const words = (v: string) =>
  v
    .split(/[,\n]/)
    .map((s) => s.trim())
    .filter(Boolean);

const TEST_DELAY_MS = 400;

interface Props {
  value: CustomRecognizerData;
  onChange: (value: CustomRecognizerData) => void;
  onSave: () => void;
  onCancel: () => void;
  saving: boolean;
  readOnly: boolean;
}

/** Kreator własnego rozpoznawacza: wzorce, lista słów, kontekst i test na żywo. */
export function RecognizerEditor({ value, onChange, onSave, onCancel, saving, readOnly }: Props) {
  const styles = useStyles();
  const { t } = useTranslation();
  const [sample, setSample] = useState('');
  const [found, setFound] = useState<Detection[] | null>(null);
  const [testError, setTestError] = useState<string | null>(null);
  const [testing, setTesting] = useState(false);
  const [selected, setSelected] = useState<number | null>(null);
  // Pola tekstowe list trzymamy jako tekst, żeby nie gubić przecinka czy pustego wiersza w trakcie pisania.
  const [denyText, setDenyText] = useState(value.deny_list.join('\n'));
  const [contextText, setContextText] = useState(value.context.join(', '));

  const update = (patch: Partial<CustomRecognizerData>) => onChange({ ...value, ...patch });
  const setPattern = (index: number, patch: Partial<RecognizerPattern>) =>
    update({ patterns: value.patterns.map((p, i) => (i === index ? { ...p, ...patch } : p)) });

  // Test na żywo: po każdej zmianie definicji lub tekstu (z opóźnieniem, bez zapisu).
  const definition = JSON.stringify(value);
  useEffect(() => {
    if (!sample.trim()) {
      setFound(null);
      setTestError(null);
      return;
    }
    const controller = new AbortController();
    const timer = setTimeout(() => {
      const data = JSON.parse(definition) as CustomRecognizerData;
      const probe = {
        ...data,
        name: data.name.trim() || 'test',
        entity_type: data.entity_type.trim() || 'TEST',
        patterns: data.patterns.filter((p) => p.regex),
      };
      setTesting(true);
      recognizersApi.test(probe, sample, controller.signal).then(
        (r) => {
          setFound(r.detections);
          setTestError(null);
          setSelected(null);
          setTesting(false);
        },
        (e: Error) => {
          if (e.name === 'AbortError') return;
          setFound(null);
          setTestError(e.message);
          setTesting(false);
        },
      );
    }, TEST_DELAY_MS);
    return () => {
      clearTimeout(timer);
      controller.abort();
    };
  }, [definition, sample]);

  return (
    <div className={styles.editor}>
      <div className={styles.row}>
        <Field label={t('recognizers.name')} required>
          <Input
            value={value.name}
            onChange={(_, d) => update({ name: d.value })}
            disabled={readOnly}
          />
        </Field>
        <Field
          label={t('recognizers.entity_type')}
          hint={t('recognizers.entity_type_hint')}
          required
        >
          <Input
            value={value.entity_type}
            onChange={(_, d) => update({ entity_type: d.value.toUpperCase() })}
            disabled={readOnly}
          />
        </Field>
        <Field label={t('recognizers.language')}>
          <Dropdown
            value={t(`language.${value.language}`)}
            selectedOptions={[value.language]}
            onOptionSelect={(_, d) => update({ language: d.optionValue as 'pl' | 'en' })}
            disabled={readOnly}
            style={{ minWidth: 140 }}
          >
            <Option value="pl">{t('language.pl')}</Option>
            <Option value="en">{t('language.en')}</Option>
          </Dropdown>
        </Field>
        <Switch
          label={t('recognizers.enabled')}
          checked={value.enabled}
          onChange={(_, d) => update({ enabled: d.checked })}
          disabled={readOnly}
        />
      </div>

      <div className={styles.results}>
        <Body1Strong>{t('recognizers.patterns')}</Body1Strong>
        <Caption1>{t('recognizers.patterns_hint')}</Caption1>
      </div>
      {value.patterns.map((p, i) => (
        <div key={i} className={styles.pattern}>
          <Field label={t('recognizers.pattern_name')}>
            <Input
              value={p.name}
              onChange={(_, d) => setPattern(i, { name: d.value })}
              disabled={readOnly}
            />
          </Field>
          <Field label={t('recognizers.pattern_regex')}>
            <Input
              className={styles.regex}
              value={p.regex}
              onChange={(_, d) => setPattern(i, { regex: d.value })}
              disabled={readOnly}
              placeholder="\bSO\.\d{4}\.\d+\.\d{4}\b"
            />
          </Field>
          <Field label={t('recognizers.pattern_score')}>
            <Input
              type="number"
              min={0.01}
              max={1}
              step={0.05}
              value={String(p.score)}
              onChange={(_, d) => setPattern(i, { score: Number(d.value) })}
              disabled={readOnly}
            />
          </Field>
          <Button
            icon={<DeleteRegular />}
            aria-label={t('recognizers.pattern_remove')}
            title={t('recognizers.pattern_remove')}
            onClick={() => update({ patterns: value.patterns.filter((_, j) => j !== i) })}
            disabled={readOnly}
          />
        </div>
      ))}
      <div>
        <Button
          icon={<AddRegular />}
          onClick={() =>
            update({ patterns: [...value.patterns, { name: 'wzorzec', regex: '', score: 0.6 }] })
          }
          disabled={readOnly}
        >
          {t('recognizers.pattern_add')}
        </Button>
      </div>

      <div className={styles.row}>
        <Field
          label={t('recognizers.deny_list')}
          hint={t('recognizers.deny_list_hint')}
          style={{ flex: '1 1 260px' }}
        >
          <Textarea
            value={denyText}
            onChange={(_, d) => {
              setDenyText(d.value);
              update({ deny_list: lines(d.value) });
            }}
            rows={4}
            resize="vertical"
            disabled={readOnly}
          />
        </Field>
        <Field
          label={t('recognizers.context')}
          hint={t('recognizers.context_hint')}
          style={{ flex: '1 1 260px' }}
        >
          <Textarea
            value={contextText}
            onChange={(_, d) => {
              setContextText(d.value);
              update({ context: words(d.value) });
            }}
            rows={4}
            resize="vertical"
            disabled={readOnly}
          />
        </Field>
      </div>
      <Checkbox
        label={t('recognizers.case_sensitive')}
        checked={value.case_sensitive}
        onChange={(_, d) => update({ case_sensitive: !!d.checked })}
        disabled={readOnly}
      />

      <Field label={t('recognizers.test_text')} hint={t('recognizers.test_hint')}>
        <Textarea
          value={sample}
          onChange={(_, d) => setSample(d.value)}
          rows={4}
          resize="vertical"
        />
      </Field>
      {testing && <Spinner size="tiny" label={t('recognizers.testing')} labelPosition="after" />}
      {testError && (
        <MessageBar intent="warning" layout="multiline">
          <MessageBarBody>{testError}</MessageBarBody>
        </MessageBar>
      )}
      {found && (
        <div className={styles.results}>
          <Body1Strong>{t('recognizers.test_found', { count: found.length })}</Body1Strong>
          {found.length > 0 && (
            <>
              <HighlightedText
                text={sample}
                detections={found}
                selected={selected}
                onSelect={setSelected}
                compact
              />
              {found.map((d, i) => (
                <Caption1 key={`${d.start}-${d.end}`}>
                  {t('recognizers.test_item', {
                    text: d.text ?? sample.slice(d.start, d.end),
                    score: Math.round(d.score * 100),
                  })}
                  {d.explanation?.pattern_name &&
                    ` · ${t('recognizers.test_pattern', { name: d.explanation.pattern_name })}`}
                  {d.explanation?.supportive_context_word &&
                    ` · ${t('recognizers.test_context', {
                      word: d.explanation.supportive_context_word,
                    })}`}
                  {i === selected ? ' ◀' : ''}
                </Caption1>
              ))}
            </>
          )}
        </div>
      )}

      {!readOnly && (
        <div className={styles.row}>
          <Button appearance="primary" icon={<SaveRegular />} onClick={onSave} disabled={saving}>
            {t('common.save')}
          </Button>
          <Button icon={<DismissRegular />} onClick={onCancel}>
            {t('common.cancel')}
          </Button>
        </div>
      )}
    </div>
  );
}
