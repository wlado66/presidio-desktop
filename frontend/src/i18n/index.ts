import i18n from 'i18next';
import { initReactI18next } from 'react-i18next';
import en from './en.json';
import pl from './pl.json';

export const SUPPORTED_LANGUAGES = ['pl', 'en'] as const;
export type UiLanguage = (typeof SUPPORTED_LANGUAGES)[number];
const STORAGE_KEY = 'anonimizator.uiLanguage';

function storedLanguage(): UiLanguage {
  try {
    const value = localStorage.getItem(STORAGE_KEY);
    if (value === 'pl' || value === 'en') return value;
  } catch {
    // brak dostępu do localStorage – zostaje domyślny polski
  }
  return 'pl';
}

export function setUiLanguage(lang: UiLanguage): void {
  try {
    localStorage.setItem(STORAGE_KEY, lang);
  } catch {
    // ignorujemy – język działa do końca sesji
  }
  void i18n.changeLanguage(lang);
  document.documentElement.lang = lang;
}

void i18n.use(initReactI18next).init({
  resources: { pl: { translation: pl }, en: { translation: en } },
  lng: storedLanguage(),
  fallbackLng: 'pl',
  interpolation: { escapeValue: false },
});

export default i18n;
