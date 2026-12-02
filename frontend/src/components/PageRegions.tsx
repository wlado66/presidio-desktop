import {
  Body1Strong,
  Button,
  Caption1,
  Menu,
  MenuItem,
  MenuList,
  MenuPopover,
  Spinner,
  makeStyles,
  tokens,
  type PositioningVirtualElement,
} from '@fluentui/react-components';
import { ChevronLeftRegular, ChevronRightRegular, DeleteRegular } from '@fluentui/react-icons';
import { useEffect, useMemo, useRef, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { documentsApi, type Detection, type PageInfo, type Region } from '../api/client';
import { entityColor, entityLabel } from '../entities';

const useStyles = makeStyles({
  wrap: { display: 'grid', gap: '8px' },
  bar: { display: 'flex', flexWrap: 'wrap', gap: '8px', alignItems: 'center' },
  sheet: {
    position: 'relative',
    maxWidth: '900px',
    border: `1px solid ${tokens.colorNeutralStroke1}`,
    cursor: 'crosshair',
    userSelect: 'none',
    touchAction: 'none',
    backgroundColor: '#fff',
  },
  image: { display: 'block', width: '100%', height: 'auto', pointerEvents: 'none' },
  box: {
    position: 'absolute',
    padding: 0,
    border: '2px solid',
    borderRadius: '2px',
    cursor: 'pointer',
    opacity: 0.55,
    ':hover': { opacity: 0.8 },
    ':focus-visible': { outline: `2px solid ${tokens.colorBrandStroke1}`, opacity: 0.8 },
  },
  area: {
    backgroundColor: '#000',
    border: `2px solid ${tokens.colorPaletteRedBorder2}`,
    opacity: 0.7,
  },
  highlight: {
    position: 'absolute',
    pointerEvents: 'none',
    outline: `3px solid ${tokens.colorBrandStroke1}`,
    outlineOffset: '2px',
    backgroundColor: 'rgba(255, 214, 0, 0.35)',
  },
  drawing: {
    position: 'absolute',
    border: `2px dashed ${tokens.colorPaletteRedBorder2}`,
    backgroundColor: 'rgba(0,0,0,0.35)',
    pointerEvents: 'none',
  },
});

type Box = [number, number, number, number];
type Hit =
  | { kind: 'area'; index: number; x: number; y: number }
  | { kind: 'detection'; segmentId: string; index: number; x: number; y: number };

/** Ramki wykrycia ze słów strony: słowa w jednej linii łączone w jeden prostokąt. */
export function detectionBoxes(page: PageInfo, d: Detection): Box[] {
  const boxes: Box[] = [];
  for (const w of page.words) {
    if (w.end <= d.start || w.start >= d.end) continue;
    const last = boxes.at(-1);
    if (last && Math.abs(last[1] - w.box[1]) < (last[3] - last[1]) * 0.5) {
      boxes[boxes.length - 1] = [
        Math.min(last[0], w.box[0]),
        Math.min(last[1], w.box[1]),
        Math.max(last[2], w.box[2]),
        Math.max(last[3], w.box[3]),
      ];
    } else {
      boxes.push([...w.box]);
    }
  }
  return boxes;
}

function point(x: number, y: number): PositioningVirtualElement {
  return {
    getBoundingClientRect: () =>
      ({ x, y, top: y, left: x, bottom: y, right: x, width: 0, height: 0 }) as DOMRect,
  };
}

const pct = (v: number) => `${(v * 100).toFixed(3)}%`;
const MIN_SIZE = 0.005;

/** Wykrycie wskazane na liście (podświetlane na obrazie). */
export interface DetectionRef {
  segmentId: string;
  index: number;
}

interface Props {
  itemId: string;
  detections: Record<string, Detection[]>;
  regions: Region[];
  disabled?: boolean;
  onAddRegion: (region: Region) => void;
  onRemoveRegion: (index: number) => void;
  onRemoveDetection: (segmentId: string, index: number) => void;
  /** Wykrycie do podświetlenia (także odznaczone); przełącza na jego stronę. */
  highlight?: DetectionRef | null;
  /** Bieżąca strona sterowana z zewnątrz (np. wspólna z podglądem wyniku). */
  page?: number;
  onPageChange?: (page: number) => void;
  /** Wczytane strony (np. do liczby stron w podglądzie wyniku). */
  onPagesLoaded?: (pages: PageInfo[]) => void;
  title?: string;
  hint?: string;
}

/**
 * Podgląd stron PDF/obrazu: ramki wykryć (kolor typu), ręczne obszary (czarne).
 * Przeciągnięcie myszą dodaje prostokąt do zaczernienia, kliknięcie ramki ją usuwa.
 */
export function PageRegions({
  itemId,
  detections,
  regions,
  disabled,
  onAddRegion,
  onRemoveRegion,
  onRemoveDetection,
  highlight,
  page: controlledPage,
  onPageChange,
  onPagesLoaded,
  title,
  hint,
}: Props) {
  const styles = useStyles();
  const { t } = useTranslation();
  const [pages, setPages] = useState<PageInfo[] | null>(null);
  const [ownIndex, setOwnIndex] = useState(0);
  const index = controlledPage ?? ownIndex;
  const pageChange = useRef(onPageChange);
  pageChange.current = onPageChange;
  const pagesLoaded = useRef(onPagesLoaded);
  pagesLoaded.current = onPagesLoaded;
  const setIndex = (n: number) => {
    setOwnIndex(n);
    pageChange.current?.(n);
  };
  const [drag, setDrag] = useState<{ x0: number; y0: number; x1: number; y1: number } | null>(null);
  const [hit, setHit] = useState<Hit | null>(null);
  const sheet = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let active = true;
    setPages(null);
    setOwnIndex(0);
    pageChange.current?.(0);
    documentsApi.pages(itemId).then(
      (p) => {
        if (!active) return;
        setPages(p);
        pagesLoaded.current?.(p);
      },
      () => active && setPages([]),
    );
    return () => {
      active = false;
    };
  }, [itemId]);

  // Wskazane wykrycie z innej strony: przełącz na stronę z jego fragmentem.
  useEffect(() => {
    if (!highlight || !pages) return;
    const target = pages.find((p) => p.segment_id === highlight.segmentId);
    if (target && target.index !== index) {
      setOwnIndex(target.index);
      pageChange.current?.(target.index);
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps -- tylko przy zmianie wskazania
  }, [highlight, pages]);

  const page = pages?.[index];
  const boxes = useMemo(() => {
    if (!page?.segment_id) return [];
    const segmentId = page.segment_id;
    return (detections[segmentId] ?? []).flatMap((d, i) =>
      d.excluded ? [] : detectionBoxes(page, d).map((box) => ({ box, d, i, segmentId })),
    );
  }, [page, detections]);
  const highlighted = useMemo(() => {
    if (!highlight || !page || page.segment_id !== highlight.segmentId) return [];
    const d = detections[highlight.segmentId]?.[highlight.index];
    return d ? detectionBoxes(page, d) : [];
  }, [highlight, page, detections]);
  const highlightRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    highlightRef.current?.scrollIntoView?.({ block: 'nearest', behavior: 'smooth' });
  }, [highlighted]);

  if (pages === null) return <Spinner size="tiny" label={t('review.pages.loading')} />;
  if (!pages.length || !page) return null;
  const pageRegions = regions.map((r, i) => ({ r, i })).filter(({ r }) => r.page === page.index);

  const fraction = (e: React.PointerEvent) => {
    const rect = sheet.current!.getBoundingClientRect();
    const clamp = (v: number) => Math.min(1, Math.max(0, v));
    return {
      x: clamp((e.clientX - rect.left) / (rect.width || 1)),
      y: clamp((e.clientY - rect.top) / (rect.height || 1)),
    };
  };

  return (
    <div className={styles.wrap}>
      <Body1Strong>{title ?? t('review.pages.title')}</Body1Strong>
      <Caption1>{hint ?? t('review.pages.hint')}</Caption1>
      <div className={styles.bar}>
        <Button
          size="small"
          icon={<ChevronLeftRegular />}
          aria-label={t('review.pages.prev')}
          disabled={index === 0}
          onClick={() => setIndex(index - 1)}
        />
        <Caption1>
          {t('review.pages.page', { n: index + 1, total: pages.length })} · {page.label}
        </Caption1>
        <Button
          size="small"
          icon={<ChevronRightRegular />}
          aria-label={t('review.pages.next')}
          disabled={index >= pages.length - 1}
          onClick={() => setIndex(index + 1)}
        />
        <Caption1>{t('review.pages.areas', { count: regions.length })}</Caption1>
      </div>
      <div
        ref={sheet}
        className={styles.sheet}
        data-testid="page-sheet"
        style={{ aspectRatio: `${page.width} / ${page.height}` }}
        onPointerDown={(e) => {
          if (disabled || e.button !== 0 || e.target !== e.currentTarget) return;
          const { x, y } = fraction(e);
          setDrag({ x0: x, y0: y, x1: x, y1: y });
          e.currentTarget.setPointerCapture?.(e.pointerId);
        }}
        onPointerMove={(e) => {
          if (!drag) return;
          const { x, y } = fraction(e);
          setDrag({ ...drag, x1: x, y1: y });
        }}
        onPointerUp={(e) => {
          if (!drag) return;
          const { x, y } = fraction(e);
          const r = {
            page: page.index,
            x0: Math.min(drag.x0, x),
            y0: Math.min(drag.y0, y),
            x1: Math.max(drag.x0, x),
            y1: Math.max(drag.y0, y),
          };
          setDrag(null);
          if (r.x1 - r.x0 >= MIN_SIZE && r.y1 - r.y0 >= MIN_SIZE) onAddRegion(r);
        }}
      >
        <img
          className={styles.image}
          src={documentsApi.pageImageUrl(itemId, page.index)}
          alt={t('review.pages.image_alt', { n: index + 1 })}
          draggable={false}
        />
        {boxes.map(({ box, d, i, segmentId }, k) => (
          <button
            key={`d${k}`}
            type="button"
            className={styles.box}
            title={entityLabel(t, d.entity_type)}
            aria-label={`${entityLabel(t, d.entity_type)}: ${t('review.pages.remove_detection')}`}
            style={{
              left: pct(box[0]),
              top: pct(box[1]),
              width: pct(box[2] - box[0]),
              height: pct(box[3] - box[1]),
              backgroundColor: entityColor(d.entity_type),
              borderColor: entityColor(d.entity_type),
            }}
            onClick={(e) =>
              setHit({ kind: 'detection', segmentId, index: i, x: e.clientX, y: e.clientY })
            }
          />
        ))}
        {pageRegions.map(({ r, i }) => (
          <button
            key={`r${i}`}
            type="button"
            className={`${styles.box} ${styles.area}`}
            aria-label={t('review.pages.remove_area')}
            style={{
              left: pct(r.x0),
              top: pct(r.y0),
              width: pct(r.x1 - r.x0),
              height: pct(r.y1 - r.y0),
            }}
            onClick={(e) => setHit({ kind: 'area', index: i, x: e.clientX, y: e.clientY })}
          />
        ))}
        {highlighted.map((box, k) => (
          <div
            key={`h${k}`}
            ref={k === 0 ? highlightRef : undefined}
            className={styles.highlight}
            data-testid="detection-highlight"
            style={{
              left: pct(box[0]),
              top: pct(box[1]),
              width: pct(box[2] - box[0]),
              height: pct(box[3] - box[1]),
            }}
          />
        ))}
        {drag && (
          <div
            className={styles.drawing}
            style={{
              left: pct(Math.min(drag.x0, drag.x1)),
              top: pct(Math.min(drag.y0, drag.y1)),
              width: pct(Math.abs(drag.x1 - drag.x0)),
              height: pct(Math.abs(drag.y1 - drag.y0)),
            }}
          />
        )}
      </div>
      {hit && (
        <Menu
          open
          onOpenChange={(_, d) => !d.open && setHit(null)}
          positioning={{ target: point(hit.x, hit.y), position: 'below', align: 'start' }}
        >
          <MenuPopover>
            <MenuList>
              <MenuItem
                icon={<DeleteRegular />}
                disabled={disabled}
                onClick={() => {
                  if (hit.kind === 'area') onRemoveRegion(hit.index);
                  else onRemoveDetection(hit.segmentId, hit.index);
                  setHit(null);
                }}
              >
                {hit.kind === 'area'
                  ? t('review.pages.remove_area')
                  : t('review.pages.remove_detection')}
              </MenuItem>
            </MenuList>
          </MenuPopover>
        </Menu>
      )}
    </div>
  );
}
