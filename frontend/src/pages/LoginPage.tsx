import {
  Body1,
  Button,
  Card,
  Field,
  Input,
  MessageBar,
  MessageBarBody,
  Title2,
  makeStyles,
  tokens,
} from '@fluentui/react-components';
import { ShieldKeyholeRegular } from '@fluentui/react-icons';
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { authApi } from '../api/client';
import { useAuth } from '../auth';
import { LanguageSwitcher } from '../components/LanguageSwitcher';

const useStyles = makeStyles({
  wrap: {
    minHeight: '100vh',
    display: 'grid',
    placeItems: 'center',
    padding: '16px',
    backgroundColor: tokens.colorNeutralBackground2,
  },
  card: { width: 'min(420px, 100%)', padding: '24px', gap: '16px' },
  head: { display: 'flex', alignItems: 'center', gap: '12px' },
});

export function LoginPage() {
  const styles = useStyles();
  const { t } = useTranslation();
  const { signedIn } = useAuth();
  const [login, setLogin] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setError(null);
    setBusy(true);
    try {
      signedIn(await authApi.login(login, password));
    } catch (err) {
      setError((err as Error).message);
      setPassword('');
    } finally {
      setBusy(false);
    }
  };

  return (
    <main className={styles.wrap}>
      <Card className={styles.card}>
        <div className={styles.head}>
          <ShieldKeyholeRegular fontSize={32} aria-hidden />
          <Title2 as="h1">{t('app.title')}</Title2>
        </div>
        <Body1>{t('login.intro')}</Body1>
        {error && (
          <MessageBar intent="error" layout="multiline">
            <MessageBarBody>{error}</MessageBarBody>
          </MessageBar>
        )}
        <form onSubmit={(e) => void submit(e)} style={{ display: 'grid', gap: 16 }}>
          <Field label={t('login.login')} hint={t('login.login_hint')} required>
            <Input
              value={login}
              onChange={(_, d) => setLogin(d.value)}
              autoComplete="username"
              autoFocus
            />
          </Field>
          <Field label={t('login.password')} required>
            <Input
              type="password"
              value={password}
              onChange={(_, d) => setPassword(d.value)}
              autoComplete="current-password"
            />
          </Field>
          <Button appearance="primary" type="submit" disabled={busy || !login || !password}>
            {busy ? t('login.signing_in') : t('login.submit')}
          </Button>
        </form>
        <LanguageSwitcher />
      </Card>
    </main>
  );
}
