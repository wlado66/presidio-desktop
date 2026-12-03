import {
  Badge,
  Body1,
  Button,
  Caption1,
  Field,
  Input,
  MessageBar,
  MessageBarBody,
  Spinner,
  Subtitle2,
  Switch,
  Table,
  TableBody,
  TableCell,
  TableHeader,
  TableHeaderCell,
  TableRow,
  Title2,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { AddRegular, DeleteRegular, EditRegular, SearchRegular } from '@fluentui/react-icons';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import {
  emptyRecognizer,
  recognizersApi,
  type BuiltinRecognizer,
  type CustomRecognizer,
  type CustomRecognizerData,
} from '../api/client';
import { useAuth } from '../auth';
import { RecognizerEditor } from '../components/RecognizerEditor';
import { entityLabel } from '../entities';

const useStyles = makeStyles({
  page: { display: 'grid', gap: '16px', gridTemplateColumns: 'minmax(0, 1fr)', maxWidth: '1200px' },
  section: { display: 'grid', gap: '8px' },
  row: { display: 'flex', flexWrap: 'wrap', gap: '8px', alignItems: 'center' },
  muted: { color: tokens.colorNeutralForeground3 },
  off: { color: tokens.colorNeutralForeground4 },
});

/** Edytowany rozpoznawacz własny: id = null oznacza nowy. */
interface Draft {
  id: number | null;
  data: CustomRecognizerData;
}

function stripId(r: CustomRecognizer): CustomRecognizerData {
  const { id: _id, ...data } = r;
  return data;
}

export function RecognizersPage() {
  const styles = useStyles();
  const { t } = useTranslation();
  const { can } = useAuth();
  const admin = can('admin');
  const [builtin, setBuiltin] = useState<BuiltinRecognizer[] | null>(null);
  const [custom, setCustom] = useState<CustomRecognizer[]>([]);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);
  const [draft, setDraft] = useState<Draft | null>(null);
  const [saving, setSaving] = useState(false);
  const [query, setQuery] = useState('');

  const reload = useCallback(async () => {
    try {
      const data = await recognizersApi.list();
      setBuiltin(data.builtin);
      setCustom(data.custom);
      setLoadError(null);
    } catch (e) {
      setLoadError((e as Error).message);
    }
  }, []);

  // Silnik może się jeszcze uruchamiać: ponawiamy, dopóki lista nie przyjdzie.
  useEffect(() => {
    if (builtin !== null) return;
    void reload();
    const timer = setInterval(() => void reload(), 3000);
    return () => clearInterval(timer);
  }, [builtin, reload]);

  const visible = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!builtin || !q) return builtin ?? [];
    return builtin.filter(
      (b) =>
        b.name.toLowerCase().includes(q) ||
        b.entities.some(
          (e) => e.toLowerCase().includes(q) || entityLabel(t, e).toLowerCase().includes(q),
        ),
    );
  }, [builtin, query, t]);

  const toggleBuiltin = async (b: BuiltinRecognizer, enabled: boolean) => {
    setError(null);
    setNotice(null);
    try {
      const updated = await recognizersApi.setBuiltin(b.name, enabled);
      setBuiltin((list) => list?.map((x) => (x.name === b.name ? updated : x)) ?? list);
    } catch (e) {
      setError(t('common.error', { message: (e as Error).message }));
    }
  };

  const toggleCustom = async (r: CustomRecognizer, enabled: boolean) => {
    setError(null);
    setNotice(null);
    try {
      await recognizersApi.update(r.id, { ...stripId(r), enabled });
      await reload();
    } catch (e) {
      setError(t('common.error', { message: (e as Error).message }));
    }
  };

  const save = async () => {
    if (!draft) return;
    setSaving(true);
    setError(null);
    setNotice(null);
    try {
      const saved =
        draft.id === null
          ? await recognizersApi.create(draft.data)
          : await recognizersApi.update(draft.id, draft.data);
      setDraft(null);
      setNotice(t('recognizers.saved', { name: saved.name }));
      await reload();
    } catch (e) {
      setError(t('common.error', { message: (e as Error).message }));
    } finally {
      setSaving(false);
    }
  };

  const remove = async (r: CustomRecognizer) => {
    setError(null);
    setNotice(null);
    try {
      await recognizersApi.remove(r.id);
      if (draft?.id === r.id) setDraft(null);
      setNotice(t('recognizers.deleted', { name: r.name }));
      await reload();
    } catch (e) {
      setError(t('common.error', { message: (e as Error).message }));
    }
  };

  const kindLabel = (kind: BuiltinRecognizer['kind']) => t(`recognizers.kind_${kind}`);

  return (
    <section className={styles.page}>
      <Title2 as="h1">{t('nav.recognizers')}</Title2>
      <MessageBar intent="info" layout="multiline">
        <MessageBarBody>{t('recognizers.intro')}</MessageBarBody>
      </MessageBar>
      {!admin && (
        <MessageBar intent="warning" layout="multiline">
          <MessageBarBody>{t('recognizers.admin_only')}</MessageBarBody>
        </MessageBar>
      )}
      {error && (
        <MessageBar intent="error" layout="multiline">
          <MessageBarBody>{error}</MessageBarBody>
        </MessageBar>
      )}
      {notice && (
        <MessageBar intent="success">
          <MessageBarBody>{notice}</MessageBarBody>
        </MessageBar>
      )}
      {builtin === null && (
        <div className={styles.row}>
          <Spinner size="tiny" />
          <Body1>{loadError ? t('common.engine_not_ready') : t('recognizers.loading')}</Body1>
        </div>
      )}

      <div className={styles.section}>
        <Subtitle2 as="h2">{t('recognizers.custom_title')}</Subtitle2>
        <Caption1 className={styles.muted}>{t('recognizers.custom_intro')}</Caption1>
        {custom.length === 0 && <Body1>{t('recognizers.custom_none')}</Body1>}
        {custom.length > 0 && (
          <Table size="small" aria-label={t('recognizers.custom_title')}>
            <TableHeader>
              <TableRow>
                <TableHeaderCell>{t('recognizers.name')}</TableHeaderCell>
                <TableHeaderCell>{t('recognizers.entity_type')}</TableHeaderCell>
                <TableHeaderCell>{t('recognizers.language')}</TableHeaderCell>
                <TableHeaderCell>{t('recognizers.definition')}</TableHeaderCell>
                <TableHeaderCell>{t('recognizers.enabled')}</TableHeaderCell>
                <TableHeaderCell />
              </TableRow>
            </TableHeader>
            <TableBody>
              {custom.map((r) => (
                <TableRow key={r.id}>
                  <TableCell>{r.name}</TableCell>
                  <TableCell>{entityLabel(t, r.entity_type)}</TableCell>
                  <TableCell>{t(`language.${r.language}`)}</TableCell>
                  <TableCell>
                    {t('recognizers.definition_summary', {
                      patterns: r.patterns.length,
                      words: r.deny_list.length,
                      contextWords: r.context.length,
                    })}
                  </TableCell>
                  <TableCell>
                    <Switch
                      checked={r.enabled}
                      onChange={(_, d) => void toggleCustom(r, d.checked)}
                      disabled={!admin}
                      aria-label={t('recognizers.toggle', { name: r.name })}
                    />
                  </TableCell>
                  <TableCell>
                    <div className={styles.row}>
                      <Button
                        size="small"
                        icon={<EditRegular />}
                        onClick={() => setDraft({ id: r.id, data: stripId(r) })}
                      >
                        {admin ? t('recognizers.edit') : t('recognizers.show')}
                      </Button>
                      {admin && (
                        <Button
                          size="small"
                          icon={<DeleteRegular />}
                          onClick={() => void remove(r)}
                          aria-label={t('recognizers.delete', { name: r.name })}
                        >
                          {t('common.delete')}
                        </Button>
                      )}
                    </div>
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
        {admin && draft === null && (
          <div>
            <Button
              appearance="primary"
              icon={<AddRegular />}
              onClick={() => {
                setNotice(null);
                setDraft({ id: null, data: emptyRecognizer() });
              }}
            >
              {t('recognizers.new')}
            </Button>
          </div>
        )}
        {draft && (
          <RecognizerEditor
            key={draft.id ?? 'new'}
            value={draft.data}
            onChange={(data) => setDraft({ ...draft, data })}
            onSave={() => void save()}
            onCancel={() => setDraft(null)}
            saving={saving}
            readOnly={!admin}
          />
        )}
      </div>

      <div className={styles.section}>
        <Subtitle2 as="h2">{t('recognizers.builtin_title')}</Subtitle2>
        <Caption1 className={styles.muted}>{t('recognizers.builtin_intro')}</Caption1>
        <Field label={t('recognizers.search')} style={{ maxWidth: 360 }}>
          <Input
            contentBefore={<SearchRegular />}
            value={query}
            onChange={(_, d) => setQuery(d.value)}
          />
        </Field>
        {builtin !== null && (
          <Table size="small" aria-label={t('recognizers.builtin_title')}>
            <TableHeader>
              <TableRow>
                <TableHeaderCell>{t('recognizers.name')}</TableHeaderCell>
                <TableHeaderCell>{t('recognizers.entities')}</TableHeaderCell>
                <TableHeaderCell>{t('recognizers.language')}</TableHeaderCell>
                <TableHeaderCell>{t('recognizers.kind')}</TableHeaderCell>
                <TableHeaderCell>{t('recognizers.enabled')}</TableHeaderCell>
              </TableRow>
            </TableHeader>
            <TableBody>
              {visible.map((b) => (
                <TableRow key={b.name}>
                  <TableCell className={b.enabled ? undefined : styles.off}>
                    {b.name}
                    {b.context.length > 0 && (
                      <Caption1 block className={styles.muted}>
                        {t('recognizers.context_words', { words: b.context.join(', ') })}
                      </Caption1>
                    )}
                  </TableCell>
                  <TableCell>{b.entities.map((e) => entityLabel(t, e)).join(', ')}</TableCell>
                  <TableCell>{b.languages.join(', ').toUpperCase()}</TableCell>
                  <TableCell>
                    <Badge appearance="outline" color={b.kind === 'ner' ? 'brand' : 'informative'}>
                      {kindLabel(b.kind)}
                    </Badge>
                  </TableCell>
                  <TableCell>
                    <Switch
                      checked={b.enabled}
                      onChange={(_, d) => void toggleBuiltin(b, d.checked)}
                      disabled={!admin}
                      aria-label={t('recognizers.toggle', { name: b.name })}
                    />
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
        {builtin !== null && visible.length === 0 && <Body1>{t('recognizers.no_match')}</Body1>}
      </div>
    </section>
  );
}
