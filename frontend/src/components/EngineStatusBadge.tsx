import { Badge, Button, Spinner, Tooltip } from '@fluentui/react-components';
import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { api, type EngineStatus } from '../api/client';

const POLL_MS = 2000;

export function EngineStatusBadge() {
  const { t } = useTranslation();
  const [status, setStatus] = useState<EngineStatus | null>(null);
  const [unreachable, setUnreachable] = useState(false);

  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const poll = async () => {
      try {
        const next = await api.engineStatus();
        if (!active) return;
        setStatus(next);
        setUnreachable(false);
        if (next.state === 'ready' || next.state === 'error') return;
      } catch {
        if (active) setUnreachable(true);
      }
      if (active) timer = setTimeout(poll, POLL_MS);
    };
    void poll();
    return () => {
      active = false;
      if (timer) clearTimeout(timer);
    };
  }, []);

  if (unreachable) return <Badge color="danger">{t('engine.unreachable')}</Badge>;
  if (!status) return <Spinner size="tiny" />;

  switch (status.state) {
    case 'ready':
      return (
        <Tooltip content={status.languages.join(', ')} relationship="description">
          <Badge color="success">{t('engine.ready')}</Badge>
        </Tooltip>
      );
    case 'loading':
      return <Spinner size="tiny" label={t('engine.loading')} labelPosition="after" />;
    case 'error':
      return (
        <Tooltip content={status.error ?? ''} relationship="description">
          <span>
            <Badge color="danger">{t('engine.error')}</Badge>{' '}
            <Button
              size="small"
              appearance="subtle"
              onClick={() => void api.engineStart().then(setStatus)}
            >
              {t('engine.retry')}
            </Button>
          </span>
        </Tooltip>
      );
    default:
      return <Badge color="informative">{t('engine.not_started')}</Badge>;
  }
}
