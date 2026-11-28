import { Dropdown, Option, useId } from '@fluentui/react-components';
import { useTranslation } from 'react-i18next';
import { SUPPORTED_LANGUAGES, setUiLanguage, type UiLanguage } from '../i18n';

export function LanguageSwitcher() {
  const { t, i18n } = useTranslation();
  const id = useId('ui-language');
  const current = i18n.language as UiLanguage;
  return (
    <Dropdown
      id={id}
      aria-label={t('language.label')}
      value={t(`language.${current}`)}
      selectedOptions={[current]}
      onOptionSelect={(_, data) => setUiLanguage(data.optionValue as UiLanguage)}
      style={{ minWidth: 130 }}
    >
      {SUPPORTED_LANGUAGES.map((lang) => (
        <Option key={lang} value={lang}>
          {t(`language.${lang}`)}
        </Option>
      ))}
    </Dropdown>
  );
}
