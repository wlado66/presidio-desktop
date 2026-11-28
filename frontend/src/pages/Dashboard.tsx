import { MessageBar, MessageBarBody, Text, Title2 } from '@fluentui/react-components';
import { useTranslation } from 'react-i18next';

export function Dashboard() {
  const { t } = useTranslation();
  return (
    <section style={{ display: 'grid', gap: 16, maxWidth: 820 }}>
      <Title2 as="h1">{t('dashboard.welcome')}</Title2>
      <Text>{t('dashboard.intro')}</Text>
      <MessageBar intent="warning" layout="multiline">
        <MessageBarBody>{t('dashboard.warning')}</MessageBarBody>
      </MessageBar>
    </section>
  );
}
