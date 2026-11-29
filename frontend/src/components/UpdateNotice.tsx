import {
  Body1,
  Button,
  Dialog,
  DialogActions,
  DialogBody,
  DialogContent,
  DialogSurface,
  DialogTitle,
  MessageBar,
  MessageBarActions,
  MessageBarBody,
  MessageBarTitle,
  ProgressBar,
  Text,
} from '@fluentui/react-components';
import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { canInstallUpdate, installUpdate } from '../desktop';
import { useUpdates } from '../updates';

const MB = 1024 * 1024;

/** Komunikat o aktualizacji (tylko administrator): pobranie z postępem i instrukcja instalacji. */
export function UpdateNotice() {
  const { t } = useTranslation();
  const { status, dismissed, dismiss, download, error } = useUpdates();
  const [open, setOpen] = useState(false);
  const [installError, setInstallError] = useState<string | null>(null);
  if (!status?.release) return null;
  const { release } = status;
  const version = release.version;

  if (status.status === 'downloading') {
    const total = status.total || release.installer_size;
    return (
      <MessageBar intent="info" layout="multiline" style={{ marginBottom: 16 }}>
        <MessageBarBody>
          <MessageBarTitle>{t('updates.downloading', { version })}</MessageBarTitle>
          <ProgressBar
            value={total ? status.downloaded / total : undefined}
            aria-label={t('updates.downloading', { version })}
            style={{ margin: '8px 0' }}
          />
          <Text size={200}>
            {t('updates.progress', {
              done: (status.downloaded / MB).toFixed(1),
              total: (total / MB).toFixed(1),
            })}
          </Text>
        </MessageBarBody>
      </MessageBar>
    );
  }

  if (status.status === 'ready') {
    const desktop = canInstallUpdate();
    const install = async () => {
      setInstallError(null);
      if (!(await installUpdate())) setInstallError(t('updates.install_failed'));
    };
    return (
      <>
        <MessageBar intent="success" layout="multiline" style={{ marginBottom: 16 }}>
          <MessageBarBody>
            <MessageBarTitle>{t('updates.ready_title', { version })}</MessageBarTitle>
            {t('updates.ready_body')}
          </MessageBarBody>
          <MessageBarActions>
            <Button appearance="primary" onClick={() => setOpen(true)}>
              {t('updates.install')}
            </Button>
          </MessageBarActions>
        </MessageBar>
        <Dialog open={open} onOpenChange={(_, d) => setOpen(d.open)}>
          <DialogSurface>
            <DialogBody>
              <DialogTitle>{t('updates.smartscreen_title')}</DialogTitle>
              <DialogContent style={{ display: 'grid', gap: 8 }}>
                <Body1>{t('updates.smartscreen_intro')}</Body1>
                <ol style={{ margin: 0, paddingLeft: 20 }}>
                  <li>{t('updates.smartscreen_step1')}</li>
                  <li>{t('updates.smartscreen_step2')}</li>
                  <li>{t('updates.smartscreen_step3')}</li>
                </ol>
                <Text size={200}>{t('updates.data_kept')}</Text>
                {desktop ? (
                  <Text>{t('updates.close_note')}</Text>
                ) : (
                  <>
                    <Text>{t('updates.server_note')}</Text>
                    {status.installer_path && (
                      <Text font="monospace" style={{ wordBreak: 'break-all' }}>
                        {status.installer_path}
                      </Text>
                    )}
                  </>
                )}
                {installError && (
                  <MessageBar intent="error">
                    <MessageBarBody>{installError}</MessageBarBody>
                  </MessageBar>
                )}
              </DialogContent>
              <DialogActions>
                <Button appearance="secondary" onClick={() => setOpen(false)}>
                  {t('updates.later')}
                </Button>
                {desktop && (
                  <Button appearance="primary" onClick={() => void install()}>
                    {t('updates.close_and_install')}
                  </Button>
                )}
              </DialogActions>
            </DialogBody>
          </DialogSurface>
        </Dialog>
      </>
    );
  }

  if (dismissed || (status.status !== 'available' && status.status !== 'error')) return null;
  const failed = status.status === 'error';
  return (
    <MessageBar intent={failed ? 'error' : 'info'} layout="multiline" style={{ marginBottom: 16 }}>
      <MessageBarBody>
        <MessageBarTitle>{t('updates.available', { version })}</MessageBarTitle>
        {failed ? (
          <Text>{status.error}</Text>
        ) : (
          release.notes && (
            <div
              style={{ whiteSpace: 'pre-wrap', maxHeight: 180, overflowY: 'auto', marginTop: 4 }}
              aria-label={t('updates.notes')}
            >
              {release.notes}
            </div>
          )
        )}
        {error && <Text>{error}</Text>}
      </MessageBarBody>
      <MessageBarActions>
        <Button appearance="primary" onClick={() => void download()}>
          {failed ? t('updates.retry') : t('updates.download_install')}
        </Button>
        <Button onClick={dismiss}>{t('updates.later')}</Button>
      </MessageBarActions>
    </MessageBar>
  );
}
