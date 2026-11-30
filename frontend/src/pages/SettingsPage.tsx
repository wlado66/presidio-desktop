import {
  Button,
  Caption1,
  MessageBar,
  MessageBarBody,
  Spinner,
  Switch,
  Text,
  Title2,
  Title3,
} from '@fluentui/react-components';
import { ArrowSyncRegular } from '@fluentui/react-icons';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useAuth } from '../auth';
import { useUpdates } from '../updates';

/** Ustawienia. Na razie: aktualizacje (administrator). Język interfejsu jest w nagłówku. */
export function SettingsPage() {
  const { t } = useTranslation();
  const { can } = useAuth();
  return (
    <section style={{ display: 'grid', gap: 16, maxWidth: 820 }}>
      <Title2 as="h1">{t('nav.settings')}</Title2>
      <Text>{t('settings.language_hint')}</Text>
      {can('admin') ? <UpdateSettings /> : <Text>{t('settings.admin_only')}</Text>}
    </section>
  );
}

function UpdateSettings() {
  const { t } = useTranslation();
  const { status, check, setEnabled, error } = useUpdates();
  const [checking, setChecking] = useState(false);
  const [result, setResult] = useState<string | null>(null);
  if (!status) return null;

  const onCheck = async () => {
    setChecking(true);
    setResult(null);
    const next = await check();
    setChecking(false);
    if (!next) return;
    if (next.status === 'available' && next.release)
      setResult(t('updates.available', { version: next.release.version }));
    else if (next.last_check_failed) setResult(t('updates.check_failed'));
    else if (next.status === 'up_to_date') setResult(t('updates.up_to_date'));
  };

  return (
    <div style={{ display: 'grid', gap: 8 }}>
      <Title3 as="h2">{t('settings.updates_title')}</Title3>
      <Text>{t('settings.current_version', { version: status.current_version })}</Text>
      <Switch
        checked={status.enabled}
        disabled={status.policy_disabled}
        label={t('settings.check_updates')}
        onChange={(_, d) => void setEnabled(d.checked)}
      />
      {status.policy_disabled && <Caption1>{t('settings.policy_disabled')}</Caption1>}
      <Caption1>{t('settings.privacy')}</Caption1>
      <div>
        <Button
          icon={checking ? <Spinner size="tiny" /> : <ArrowSyncRegular />}
          disabled={checking || !status.enabled}
          onClick={() => void onCheck()}
        >
          {t('settings.check_now')}
        </Button>
      </div>
      {result && (
        <MessageBar intent="info">
          <MessageBarBody>{result}</MessageBarBody>
        </MessageBar>
      )}
      {error && (
        <MessageBar intent="error">
          <MessageBarBody>{error}</MessageBarBody>
        </MessageBar>
      )}
    </div>
  );
}
