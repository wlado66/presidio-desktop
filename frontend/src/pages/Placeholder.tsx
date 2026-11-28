import { Text, Title2 } from '@fluentui/react-components';
import { useTranslation } from 'react-i18next';

export function Placeholder({ titleKey }: { titleKey: string }) {
  const { t } = useTranslation();
  return (
    <section style={{ display: 'grid', gap: 12 }}>
      <Title2 as="h1">{t(titleKey)}</Title2>
      <Text>{t('placeholder')}</Text>
    </section>
  );
}
