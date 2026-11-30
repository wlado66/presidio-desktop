import {
  Body1,
  Button,
  MessageBar,
  MessageBarBody,
  Title3,
  makeStyles,
} from '@fluentui/react-components';
import { ArrowSyncRegular } from '@fluentui/react-icons';
import { useTranslation } from 'react-i18next';

const useStyles = makeStyles({
  root: {
    maxWidth: '640px',
    margin: '80px auto',
    padding: '0 24px',
    display: 'flex',
    flexDirection: 'column',
    gap: '16px',
  },
  steps: { margin: 0, paddingLeft: '20px', display: 'grid', gap: '8px' },
  path: { wordBreak: 'break-all' },
});

/** Ekran startu, gdy usługa aplikacji nie odpowiedziała na sprawdzenie sesji. */
export function StartupError({ onRetry }: { onRetry: () => void }) {
  const styles = useStyles();
  const { t } = useTranslation();
  return (
    <main className={styles.root}>
      <Title3 as="h1">{t('startup.title')}</Title3>
      <MessageBar intent="error">
        <MessageBarBody>{t('startup.body')}</MessageBarBody>
      </MessageBar>
      <Body1>{t('startup.steps_title')}</Body1>
      <ol className={styles.steps}>
        <li>{t('startup.step_retry')}</li>
        <li>{t('startup.step_restart')}</li>
        <li>
          {t('startup.step_report')}
          <br />
          <code className={styles.path}>{t('startup.log_path')}</code>
        </li>
      </ol>
      <div>
        <Button appearance="primary" icon={<ArrowSyncRegular />} onClick={onRetry}>
          {t('startup.retry')}
        </Button>
      </div>
    </main>
  );
}
