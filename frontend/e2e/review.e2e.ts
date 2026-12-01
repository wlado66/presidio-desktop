import { expect, test, type Page } from '@playwright/test';
import { TEXT, injectPywebviewNoSelect, mockDocumentsApi } from './mockApi';

/** Zaznacza myszą słowo w podglądzie fragmentu (przeciągnięcie jak użytkownik). */
async function selectWord(page: Page, word: string) {
  const box = page.locator('[aria-label^="Podgląd z wykryciami"]').first();
  await box.scrollIntoViewIfNeeded();
  const r = await box.evaluate((el, w) => {
    const walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT);
    let node: Node | null;
    while ((node = walker.nextNode())) {
      const i = node.textContent?.indexOf(w) ?? -1;
      if (i < 0) continue;
      const range = document.createRange();
      range.setStart(node, i);
      range.setEnd(node, i + w.length);
      const rects = range.getClientRects();
      const a = rects[0];
      const b = rects[rects.length - 1];
      return { x1: a.left + 1, x2: b.right - 1, y: a.top + a.height / 2 };
    }
    throw new Error(`brak słowa ${w}`);
  }, word);
  await page.mouse.move(r.x1, r.y);
  await page.mouse.down();
  await page.mouse.move(r.x2, r.y, { steps: 8 });
  await page.mouse.up();
  await expect.poll(() => page.evaluate(() => String(window.getSelection()))).toBe(word);
  return r;
}

async function openDocument(page: Page) {
  await page.goto('/#/dokumenty');
  await page.getByRole('button', { name: /pismo\.docx/ }).click();
  await expect(page.locator('mark[data-entity="PERSON"]')).toHaveText('Jan Kowalski');
}

for (const pywebview of [false, true]) {
  test.describe(pywebview ? 'okno pywebview (user-select: none na body)' : 'przeglądarka', () => {
    test.beforeEach(async ({ page }) => {
      if (pywebview) await injectPywebviewNoSelect(page);
    });

    test('zaznaczenie myszą + prawy przycisk dodaje ręczne wykrycie, Cofnij/Ponów', async ({
      page,
    }) => {
      const api = await mockDocumentsApi(page);
      await openDocument(page);
      const undo = page.getByRole('button', { name: 'Cofnij' });
      const redo = page.getByRole('button', { name: 'Ponów' });
      await expect(undo).toBeDisabled();
      await expect(redo).toBeDisabled();

      const r = await selectWord(page, 'Warszawie');
      await page.mouse.click(r.x1 + 4, r.y, { button: 'right' });
      const menu = page.getByRole('menu');
      await expect(menu).toBeVisible();
      await menu.getByRole('menuitem', { name: 'Anonimizuj jako…' }).click();
      await page.getByRole('menuitem', { name: 'Inne' }).first().click();

      const added = page.locator('mark[data-entity="OTHER"]');
      await expect(added).toHaveText('Warszawie');
      const start = TEXT.indexOf('Warszawie');
      expect(api.calls.at(-1)?.action).toBe('add');
      expect(api.detections()).toContainEqual(
        expect.objectContaining({ entity_type: 'OTHER', start, end: start + 9, manual: true }),
      );

      await expect(undo).toBeEnabled();
      await undo.click();
      await expect(added).toHaveCount(0);
      expect(api.calls.at(-1)?.action).toBe('undo');
      await expect(redo).toBeEnabled();
      await redo.click();
      await expect(added).toHaveText('Warszawie');
      expect(api.calls.at(-1)?.action).toBe('redo');
    });

    test('Shift+F10 otwiera menu zaznaczonego fragmentu', async ({ page }) => {
      await mockDocumentsApi(page);
      await openDocument(page);
      await selectWord(page, 'Lipowej');
      await page.keyboard.press('Shift+F10');
      await expect(page.getByRole('menuitem', { name: 'Anonimizuj jako…' })).toBeVisible();
    });

    test('kliknięcie podświetlenia: popraw zakres, zmień typ, usuń', async ({ page }) => {
      const api = await mockDocumentsApi(page);
      await openDocument(page);
      const mark = page.locator('mark').first();

      await mark.click();
      await page.getByRole('menuitem', { name: 'Popraw zakres' }).click();
      await page.getByRole('menuitem', { name: 'Skróć o ostatnie słowo' }).click();
      await expect(mark).toHaveText('Jan');
      expect(api.calls.at(-1)?.action).toBe('resize');

      await mark.click();
      await page.getByRole('menuitem', { name: 'Zmień typ' }).click();
      await page.getByRole('menuitem', { name: 'Inne' }).first().click();
      await expect(page.locator('mark[data-entity="OTHER"]')).toHaveText('Jan');
      expect(api.calls.at(-1)?.action).toBe('change_type');

      await mark.click();
      await page.getByRole('menuitem', { name: 'Usuń wykrycie' }).click();
      await expect(page.locator('mark')).toHaveCount(0);
      expect(api.calls.at(-1)?.action).toBe('remove');
      await expect(page.getByRole('button', { name: 'Cofnij' })).toBeEnabled();
    });

    test('kosz w tabeli włącza Cofnij, a Cofnij przywraca wykrycie', async ({ page }) => {
      const api = await mockDocumentsApi(page);
      await openDocument(page);
      const undo = page.getByRole('button', { name: 'Cofnij' });
      await expect(undo).toBeDisabled();

      await page.getByRole('table').getByRole('button', { name: 'Usuń wykrycie' }).click();
      await expect(page.locator('mark')).toHaveCount(0);
      expect(api.calls.at(-1)?.action).toBe('remove');
      await expect(undo).toBeEnabled();

      await undo.click();
      await expect(page.locator('mark[data-entity="PERSON"]')).toHaveText('Jan Kowalski');
      expect(api.calls.at(-1)?.action).toBe('undo');
      await expect(page.getByRole('button', { name: 'Ponów' })).toBeEnabled();
    });
  });
}
