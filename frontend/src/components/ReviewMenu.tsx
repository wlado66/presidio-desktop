import {
  Menu,
  MenuDivider,
  MenuGroup,
  MenuGroupHeader,
  MenuItem,
  MenuList,
  MenuPopover,
  MenuTrigger,
  type PositioningVirtualElement,
} from '@fluentui/react-components';
import {
  ArrowAutofitWidthRegular,
  DeleteRegular,
  EyeOffRegular,
  ShieldAddRegular,
  TagRegular,
  TextBulletListAddRegular,
} from '@fluentui/react-icons';
import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import type { Detection } from '../api/client';
import { entityLabel } from '../entities';
import { QUICK_TYPES, extendWord, shrinkWord, toWordBounds } from '../review';

/** Miejsce otwarcia menu: zaznaczony fragment albo kliknięte wykrycie. */
export type MenuTarget =
  | { kind: 'selection'; start: number; end: number; x: number; y: number }
  | { kind: 'detection'; index: number; x: number; y: number };

export interface ReviewActions {
  /** Oznacz fragment; all = wszystkie wystąpienia w dokumencie. */
  onAdd: (start: number, end: number, entity: string, all: boolean) => void;
  onRemove: (index: number) => void;
  onChangeType: (index: number, entity: string) => void;
  onResize: (index: number, start: number, end: number) => void;
  /** Usuń wszystkie wykrycia o tym samym tekście w dokumencie (brak = pozycja ukryta). */
  onRemoveAll?: (index: number) => void;
  /** Zastosuj wykrycie do wszystkich wystąpień tego tekstu (brak = pozycja ukryta). */
  onApplyAll?: (index: number) => void;
  /** Tylko „wszystkie wystąpienia” (np. tabela: fragment obowiązuje w każdej komórce). */
  allOnly?: boolean;
  /** „Dodaj do profilu”: allow = zawsze ignoruj, deny = zawsze anonimizuj. */
  onProfile?: (phrase: string, list: 'allow' | 'deny') => void;
}

interface Props extends ReviewActions {
  target: MenuTarget | null;
  text: string;
  detections: Detection[];
  entityOptions: string[];
  onClose: () => void;
}

function point(x: number, y: number): PositioningVirtualElement {
  return {
    getBoundingClientRect: () =>
      ({ x, y, top: y, left: x, bottom: y, right: x, width: 0, height: 0 }) as DOMRect,
  };
}

/**
 * Menu podręczne przeglądu: „Anonimizuj jako…” dla zaznaczonego fragmentu albo operacje
 * na klikniętym wykryciu (usuń, zmień typ, popraw zakres, wszystkie wystąpienia, profil).
 */
export function ReviewMenu({ target, text, detections, entityOptions, onClose, ...a }: Props) {
  const { t } = useTranslation();
  const more = useMemo(
    () => entityOptions.filter((e) => !QUICK_TYPES.includes(e)),
    [entityOptions],
  );
  if (!target) return null;

  const detection = target.kind === 'detection' ? detections[target.index] : undefined;
  const range: [number, number] | null =
    target.kind === 'selection'
      ? [target.start, target.end]
      : detection
        ? [detection.start, detection.end]
        : null;
  if (!range) return null;
  const phrase = text.slice(range[0], range[1]);
  const run = (fn: () => void) => () => {
    fn();
    onClose();
  };

  const typeMenu = (label: string, pick: (entity: string) => void, current?: string) => (
    <Menu>
      <MenuTrigger disableButtonEnhancement>
        <MenuItem icon={<TagRegular />}>{label}</MenuItem>
      </MenuTrigger>
      <MenuPopover>
        <MenuList>
          {QUICK_TYPES.map((e) => (
            <MenuItem key={e} disabled={e === current} onClick={run(() => pick(e))}>
              {entityLabel(t, e)}
            </MenuItem>
          ))}
          {more.length > 0 && (
            <Menu>
              <MenuTrigger disableButtonEnhancement>
                <MenuItem>{t('review.menu.more_types')}</MenuItem>
              </MenuTrigger>
              <MenuPopover>
                <MenuList>
                  {more.map((e) => (
                    <MenuItem key={e} disabled={e === current} onClick={run(() => pick(e))}>
                      {entityLabel(t, e)}
                    </MenuItem>
                  ))}
                </MenuList>
              </MenuPopover>
            </Menu>
          )}
        </MenuList>
      </MenuPopover>
    </Menu>
  );

  const profileItems = a.onProfile && (
    <>
      <MenuDivider />
      <MenuGroup>
        <MenuGroupHeader>{t('review.menu.profile')}</MenuGroupHeader>
        <MenuItem
          icon={<ShieldAddRegular />}
          onClick={run(() => a.onProfile?.(phrase.trim(), 'deny'))}
        >
          {t('review.menu.profile_deny')}
        </MenuItem>
        <MenuItem
          icon={<EyeOffRegular />}
          onClick={run(() => a.onProfile?.(phrase.trim(), 'allow'))}
        >
          {t('review.menu.profile_allow')}
        </MenuItem>
      </MenuGroup>
    </>
  );

  let body: React.ReactNode;
  if (target.kind === 'selection') {
    const [start, end] = range;
    body = (
      <>
        {!a.allOnly &&
          typeMenu(t('review.menu.anonymize_as'), (e) => a.onAdd(start, end, e, false))}
        {typeMenu(t('review.menu.anonymize_all_as'), (e) => a.onAdd(start, end, e, true))}
        {profileItems}
      </>
    );
  } else if (detection) {
    const index = target.index;
    const [ws, we] = toWordBounds(text, detection.start, detection.end);
    const options: { key: string; range: [number, number] | null }[] = [
      { key: 'to_words', range: ws !== detection.start || we !== detection.end ? [ws, we] : null },
      { key: 'extend_left', range: extendWord(text, detection.start, detection.end, 'left') },
      { key: 'extend_right', range: extendWord(text, detection.start, detection.end, 'right') },
      { key: 'shrink_left', range: shrinkWord(text, detection.start, detection.end, 'left') },
      { key: 'shrink_right', range: shrinkWord(text, detection.start, detection.end, 'right') },
    ];
    body = (
      <>
        <MenuItem icon={<DeleteRegular />} onClick={run(() => a.onRemove(index))}>
          {t('review.menu.remove')}
        </MenuItem>
        {typeMenu(
          t('review.menu.change_type'),
          (e) => a.onChangeType(index, e),
          detection.entity_type,
        )}
        <Menu>
          <MenuTrigger disableButtonEnhancement>
            <MenuItem icon={<ArrowAutofitWidthRegular />}>{t('review.menu.resize')}</MenuItem>
          </MenuTrigger>
          <MenuPopover>
            <MenuList>
              {options.map(({ key, range: r }) => (
                <MenuItem
                  key={key}
                  disabled={
                    !r || (r[0] === detection.start && r[1] === detection.end) || r[0] >= r[1]
                  }
                  onClick={run(() => r && a.onResize(index, r[0], r[1]))}
                >
                  {t(`review.menu.${key}`)}
                </MenuItem>
              ))}
            </MenuList>
          </MenuPopover>
        </Menu>
        {(a.onApplyAll || a.onRemoveAll) && <MenuDivider />}
        {a.onApplyAll && (
          <MenuItem icon={<TextBulletListAddRegular />} onClick={run(() => a.onApplyAll?.(index))}>
            {t('review.menu.apply_all')}
          </MenuItem>
        )}
        {a.onRemoveAll && (
          <MenuItem icon={<DeleteRegular />} onClick={run(() => a.onRemoveAll?.(index))}>
            {t('review.menu.remove_all')}
          </MenuItem>
        )}
        {profileItems}
      </>
    );
  }

  return (
    <Menu
      open
      onOpenChange={(_, d) => !d.open && onClose()}
      positioning={{ target: point(target.x, target.y), position: 'below', align: 'start' }}
    >
      <MenuPopover aria-label={phrase.length > 40 ? `${phrase.slice(0, 40)}…` : phrase}>
        <MenuList>{body}</MenuList>
      </MenuPopover>
    </Menu>
  );
}
