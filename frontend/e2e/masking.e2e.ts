import { expect, test } from '@playwright/test';
import { mockDocumentsApi } from './mockApi';

test('eksport: przełącznik „Sposób anonimizacji: Etykiety / Czarne zacienienie”', async ({
  page,
}) => {
  await mockDocumentsApi(page);
  await page.goto('/#/dokumenty');
  await page.getByRole('button', { name: /pismo\.docx/ }).click();
  const labels = page.getByRole('radio', { name: /Etykiety/ });
  await expect(labels).toBeChecked(); // domyślnie etykiety
  const saved = page.waitForRequest(
    (r) => r.url().endsWith('/api/preferences/masking') && r.method() === 'PUT',
  );
  await page.getByRole('radio', { name: /Czarne zacienienie/ }).check();
  expect((await saved).postDataJSON()).toEqual({ style: 'blackout', block_length: null });
  await expect(page.getByText(/znakami █ na czarnym tle/)).toBeVisible();
  // Zrzut ekranu do opisu zmian: E2E_SCREENSHOT=ścieżka.png npm run e2e
  if (process.env.E2E_SCREENSHOT) {
    const area = page.getByText('Sposób anonimizacji').locator('xpath=ancestor::div[3]');
    await area.scrollIntoViewIfNeeded();
    await page.screenshot({ path: process.env.E2E_SCREENSHOT, fullPage: false });
  }
});
