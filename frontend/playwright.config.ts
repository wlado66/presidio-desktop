import { defineConfig, devices } from '@playwright/test';

/**
 * Testy end-to-end na zbudowanym UI (`npm run build`, potem `npm run e2e`).
 * API jest zamockowane w testach (page.route), backend nie jest potrzebny.
 * Na Windows używamy zainstalowanego Edge (ten sam silnik co WebView2 w oknie aplikacji),
 * gdzie indziej Chromium z Playwright (`npx playwright install chromium`).
 */
const PORT = 4179;

export default defineConfig({
  testDir: './e2e',
  testMatch: '**/*.e2e.ts',
  outputDir: './test-results',
  timeout: 30_000,
  retries: process.env.CI ? 1 : 0,
  reporter: process.env.CI ? 'github' : 'list',
  use: {
    baseURL: `http://127.0.0.1:${PORT}`,
    viewport: { width: 1280, height: 1000 },
    locale: 'pl-PL',
    trace: 'retain-on-failure',
  },
  projects: [
    {
      name: process.platform === 'win32' ? 'msedge' : 'chromium',
      use: {
        ...devices['Desktop Chrome'],
        viewport: { width: 1280, height: 1000 },
        channel: process.platform === 'win32' ? 'msedge' : undefined,
      },
    },
  ],
  webServer: {
    command: `npx vite preview --host 127.0.0.1 --port ${PORT} --strictPort`,
    url: `http://127.0.0.1:${PORT}`,
    reuseExistingServer: !process.env.CI,
  },
});
