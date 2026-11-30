import type { TFunction } from 'i18next';

/** Kolory podświetleń (dobrze czytelne w jasnym i ciemnym motywie, z czarnym tekstem). */
const PALETTE = [
  '#ffd6a5',
  '#caffbf',
  '#9bf6ff',
  '#bdb2ff',
  '#ffc6ff',
  '#fdffb6',
  '#a0c4ff',
  '#ffadad',
  '#d0f4de',
  '#e4c1f9',
];

export function entityColor(entity: string): string {
  let hash = 0;
  for (const ch of entity) hash = (hash * 31 + ch.charCodeAt(0)) >>> 0;
  return PALETTE[hash % PALETTE.length];
}

export function entityLabel(t: TFunction, entity: string): string {
  return t(`entity.${entity}`, { defaultValue: entity });
}

/** Dane szczególnej kategorii (art. 9 RODO): osobna grupa w profilu, domyślnie włączona. */
export const SPECIAL_CATEGORY_ENTITIES = [
  'HEALTH_DATA',
  'RELIGION',
  'TRADE_UNION',
  'POLITICAL_OPINION',
  'SEXUAL_ORIENTATION',
];
