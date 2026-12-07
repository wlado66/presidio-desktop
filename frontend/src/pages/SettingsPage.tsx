import {
  Button,
  Caption1,
  Field,
  MessageBar,
  MessageBarBody,
  Radio,
  RadioGroup,
  SpinButton,
  Spinner,
  Switch,
  Text,
  Title2,
  Title3,
} from '@fluentui/react-components';
import { ArrowSyncRegular } from '@fluentui/react-icons';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { MAX_BLOCK_LENGTH } from '../api/client';
import { useMaskingOptions } from '../components/MaskingChooser';
import { useAuth } from '../auth';
import { useUpdates } from '../updates';

/** Ustawienia: eksport (użytkownik), aktualizacje (administrator). Język jest w nagłówku. */
export function SettingsPage() {
  const { t } = useTranslation();
  const { can } = useAuth();
  return (
    <section style={{ display: 'grid', gap: 16, maxWidth: 820 }}>
      <Title2 as="h1">{t('nav.settings')}</Title2>
      <Text>{t('settings.language_hint')}</Text>
      <MaskingSettings />
      {can('admin') ? <UpdateSettings /> : <Text>{t('settings.admin_only')}</Text>}
    </section>
  );
}

/** Długość zacienienia w trybie „Czarne zacienienie” (ustawienie użytkownika). */
function MaskingSettings() {
  const { t } = useTranslation();
  const { masking, setMasking } = useMaskingOptions();
  const fixed = masking.block_length !== null;
  return (
    <div style={{ display: 'grid', gap: 8 }}>
      <Title3 as="h2">{t('masking.settings_title')}</Title3>
      <Field label={t('masking.length_label')}>
        <RadioGroup
          value={fixed ? 'fixed' : 'original'}
          onChange={(_, d) =>
            setMasking({ ...masking, block_length: d.value === 'fixed' ? 8 : null })
          }
        >
          <Radio value="original" label={t('masking.length_original')} />
          <Radio value="fixed" label={t('masking.length_fixed')} />
        </RadioGroup>
      </Field>
      {fixed && (
        <Field label={t('masking.length_count')}>
          <SpinButton
            min={1}
            max={MAX_BLOCK_LENGTH}
            value={masking.block_length}
            onChange={(_, d) => {
              const raw = d.value ?? Number(d.displayValue);
              if (!Number.isFinite(raw)) return;
              const n = Math.min(MAX_BLOCK_LENGTH, Math.max(1, Math.round(raw)));
              setMasking({ ...masking, block_length: n });
            }}
            style={{ maxWidth: 120 }}
          />
        </Field>
      )}
      <Caption1>{t('masking.settings_hint')}</Caption1>
    </div>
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
