import {
  Badge,
  Body1Strong,
  Button,
  Caption1,
  Card,
  Dropdown,
  Field,
  Input,
  MessageBar,
  MessageBarBody,
  Option,
  Table,
  TableBody,
  TableCell,
  TableHeader,
  TableHeaderCell,
  TableRow,
  Title2,
  makeStyles,
} from '@fluentui/react-components';
import { ArrowClockwiseRegular } from '@fluentui/react-icons';
import { useCallback, useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { auditApi, type AuditEntry, type AuditStats } from '../api/client';

const useStyles = makeStyles({
  page: { display: 'grid', gap: '16px', gridTemplateColumns: 'minmax(0, 1fr)', maxWidth: '1200px' },
  row: { display: 'flex', flexWrap: 'wrap', gap: '12px', alignItems: 'flex-end' },
  cards: {
    display: 'grid',
    gap: '12px',
    gridTemplateColumns: 'repeat(auto-fit, minmax(min(260px, 100%), 1fr))',
  },
  list: { display: 'grid', gap: '4px' },
  scroll: { overflowX: 'auto' },
});

const OPERATIONS = [
  'login',
  'logout',
  'anonymize_text',
  'analyze_document',
  'export_document',
  'batch',
  'analyze_table',
  'export_table',
  'deanonymize',
];
const PAGE = 50;
const ALL = '__all__';

function top(record: Record<string, number>, n = 8) {
  return Object.entries(record)
    .sort((a, b) => b[1] - a[1])
    .slice(0, n);
}

export function AuditPage() {
  const styles = useStyles();
  const { t, i18n } = useTranslation();
  const [stats, setStats] = useState<AuditStats | null>(null);
  const [entries, setEntries] = useState<AuditEntry[]>([]);
  const [total, setTotal] = useState(0);
  const [user, setUser] = useState('');
  const [operation, setOperation] = useState('');
  const [offset, setOffset] = useState(0);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setError(null);
    try {
      const [s, page] = await Promise.all([
        auditApi.stats(30),
        auditApi.list({ user: user.trim(), operation, limit: PAGE, offset }),
      ]);
      setStats(s);
      setEntries(page.entries);
      setTotal(page.total);
    } catch (e) {
      setError(t('common.error', { message: (e as Error).message }));
    }
  }, [user, operation, offset, t]);

  useEffect(() => {
    void load();
  }, [load]);

  const opLabel = (op: string) => t(`audit.op_${op}`, { defaultValue: op });

  return (
    <section className={styles.page}>
      <Title2 as="h1">{t('nav.audit')}</Title2>
      <MessageBar intent="info" layout="multiline">
        <MessageBarBody>{t('audit.intro')}</MessageBarBody>
      </MessageBar>
      {error && (
        <MessageBar intent="error" layout="multiline">
          <MessageBarBody>{error}</MessageBarBody>
        </MessageBar>
      )}

      {stats && (
        <div className={styles.cards}>
          {(
            [
              ['audit.stats_operations', stats.operations, opLabel],
              ['audit.stats_entities', stats.entities, (k: string) => k],
              ['audit.stats_users', stats.users, (k: string) => k],
            ] as const
          ).map(([title, record, label]) => (
            <Card key={title}>
              <Body1Strong>{t(title, { days: stats.days })}</Body1Strong>
              <div className={styles.list}>
                {top(record).length === 0 && <Caption1>{t('audit.none')}</Caption1>}
                {top(record).map(([k, v]) => (
                  <Caption1 key={k}>
                    {label(k)}: <strong>{v}</strong>
                  </Caption1>
                ))}
              </div>
            </Card>
          ))}
        </div>
      )}

      <div className={styles.row}>
        <Field label={t('audit.user')}>
          <Input
            value={user}
            onChange={(_, d) => {
              setUser(d.value);
              setOffset(0);
            }}
          />
        </Field>
        <Field label={t('audit.operation')}>
          <Dropdown
            value={operation ? opLabel(operation) : t('audit.all')}
            selectedOptions={[operation || ALL]}
            onOptionSelect={(_, d) => {
              setOperation(d.optionValue === ALL ? '' : (d.optionValue ?? ''));
              setOffset(0);
            }}
            style={{ minWidth: 220 }}
          >
            <Option value={ALL}>{t('audit.all')}</Option>
            {OPERATIONS.map((op) => (
              <Option key={op} value={op}>
                {opLabel(op)}
              </Option>
            ))}
          </Dropdown>
        </Field>
        <Button icon={<ArrowClockwiseRegular />} onClick={() => void load()}>
          {t('audit.refresh')}
        </Button>
      </div>

      <div className={styles.scroll}>
        <Table size="small" aria-label={t('audit.log')}>
          <TableHeader>
            <TableRow>
              <TableHeaderCell>{t('audit.col_time')}</TableHeaderCell>
              <TableHeaderCell>{t('audit.col_user')}</TableHeaderCell>
              <TableHeaderCell>{t('audit.col_operation')}</TableHeaderCell>
              <TableHeaderCell>{t('audit.col_file')}</TableHeaderCell>
              <TableHeaderCell>{t('audit.col_counts')}</TableHeaderCell>
            </TableRow>
          </TableHeader>
          <TableBody>
            {entries.map((e) => (
              <TableRow key={e.id}>
                <TableCell>{new Date(e.at).toLocaleString(i18n.language)}</TableCell>
                <TableCell>{e.user}</TableCell>
                <TableCell>
                  {opLabel(e.operation)}
                  {e.mode && ` (${t(`masking.mode_${e.mode}`, { defaultValue: e.mode })})`}{' '}
                  {!e.success && (
                    <Badge color="danger" appearance="tint">
                      {t('audit.failed')}
                    </Badge>
                  )}
                </TableCell>
                <TableCell>{e.filename ?? '–'}</TableCell>
                <TableCell>
                  {Object.entries(e.counts)
                    .map(([k, v]) => `${k}: ${v}`)
                    .join(', ') || '–'}
                </TableCell>
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </div>
      <div className={styles.row}>
        <Caption1>
          {t('audit.range', {
            from: total ? offset + 1 : 0,
            to: Math.min(offset + PAGE, total),
            total,
          })}
        </Caption1>
        <Button disabled={offset === 0} onClick={() => setOffset(Math.max(0, offset - PAGE))}>
          {t('audit.prev')}
        </Button>
        <Button disabled={offset + PAGE >= total} onClick={() => setOffset(offset + PAGE)}>
          {t('audit.next')}
        </Button>
      </div>
    </section>
  );
}
