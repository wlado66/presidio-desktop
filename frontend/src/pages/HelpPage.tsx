import { MessageBar, MessageBarBody, Text, Title2, Title3 } from '@fluentui/react-components';
import { useTranslation } from 'react-i18next';

const TOPICS = [
  'files',
  'review',
  'documents',
  'note',
  'tables',
  'deanonymize',
  'offline',
] as const;

/** Ekran Pomoc: najważniejsze zasady; pełna instrukcja w docs/ (skrót w menu Start). */
export function HelpPage() {
  const { t } = useTranslation();
  return (
    <section style={{ display: 'grid', gap: 16, maxWidth: 820 }}>
      <Title2 as="h1">{t('nav.help')}</Title2>
      <MessageBar intent="warning">
        <MessageBarBody>{t('help.warning')}</MessageBarBody>
      </MessageBar>
      {TOPICS.map((topic) => (
        <div key={topic} style={{ display: 'grid', gap: 4 }}>
          <Title3 as="h2">{t(`help.${topic}_title`)}</Title3>
          <Text>{t(`help.${topic}`)}</Text>
        </div>
      ))}
      <Text italic>{t('help.full_guide')}</Text>
    </section>
  );
}
