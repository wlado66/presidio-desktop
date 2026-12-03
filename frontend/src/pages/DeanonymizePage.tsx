import {
  Button,
  Caption1,
  Divider,
  Field,
  Input,
  MessageBar,
  MessageBarBody,
  Textarea,
  Title2,
  makeStyles,
} from '@fluentui/react-components';
import { CopyRegular, LockOpenRegular } from '@fluentui/react-icons';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { deanonymizeApi, type DeanonymizeResult } from '../api/client';
import { ImageRestore } from '../components/ImageRestore';

const useStyles = makeStyles({
  page: { display: 'grid', gap: '16px', gridTemplateColumns: 'minmax(0, 1fr)', maxWidth: '1000px' },
  row: { display: 'flex', flexWrap: 'wrap', gap: '12px', alignItems: 'flex-end' },
});

export function DeanonymizePage() {
  const styles = useStyles();
  const { t } = useTranslation();
  const [allowed, setAllowed] = useState<boolean | null>(null);
  const [text, setText] = useState('');
  const [key, setKey] = useState('');
  const [result, setResult] = useState<DeanonymizeResult | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    deanonymizeApi.permissions().then(
      (p) => setAllowed(p.permissions.includes('deanonymize')),
      () => setAllowed(false),
    );
  }, []);

  const run = async () => {
    setError(null);
    setBusy(true);
    try {
      setResult(await deanonymizeApi.run(text, key));
    } catch (e) {
      setResult(null);
      setError(t('common.error', { message: (e as Error).message }));
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className={styles.page}>
      <Title2 as="h1">{t('nav.deanonymize')}</Title2>
      <MessageBar intent="info" layout="multiline">
        <MessageBarBody>{t('deanonymize.intro')}</MessageBarBody>
      </MessageBar>
      {allowed === false && (
        <MessageBar intent="warning" layout="multiline">
          <MessageBarBody>{t('deanonymize.forbidden')}</MessageBarBody>
        </MessageBar>
      )}
      {error && (
        <MessageBar intent="error" layout="multiline">
          <MessageBarBody>{error}</MessageBarBody>
        </MessageBar>
      )}

      <Field label={t('deanonymize.input')}>
        <Textarea
          value={text}
          onChange={(_, d) => {
            setText(d.value);
            setResult(null);
          }}
          resize="vertical"
          rows={8}
          disabled={!allowed}
        />
      </Field>
      <div className={styles.row}>
        <Field label={t('deanonymize.key')} hint={t('deanonymize.key_hint')}>
          <Input
            type="password"
            value={key}
            onChange={(_, d) => setKey(d.value)}
            disabled={!allowed}
            style={{ minWidth: 280 }}
          />
        </Field>
        <Button
          appearance="primary"
          icon={<LockOpenRegular />}
          disabled={!allowed || busy || !text.trim() || !key}
          onClick={() => void run()}
        >
          {t('deanonymize.run')}
        </Button>
      </div>

      {result && (
        <>
          <MessageBar intent={result.items.length ? 'success' : 'warning'} layout="multiline">
            <MessageBarBody>
              {result.candidates === 0
                ? t('deanonymize.none_found')
                : t('deanonymize.summary', {
                    ok: result.items.length,
                    total: result.candidates,
                  })}
              {result.failed > 0 && result.candidates > 0 && ` ${t('deanonymize.failed')}`}
            </MessageBarBody>
          </MessageBar>
          <Field label={t('deanonymize.output')}>
            <Textarea value={result.text} readOnly resize="vertical" rows={8} />
          </Field>
          <div className={styles.row}>
            <Button
              icon={<CopyRegular />}
              onClick={() => void navigator.clipboard.writeText(result.text)}
            >
              {t('common.copy')}
            </Button>
            <Caption1>{t('deanonymize.no_store')}</Caption1>
          </div>
        </>
      )}

      <Divider />
      <ImageRestore allowed={!!allowed} />
    </section>
  );
}
