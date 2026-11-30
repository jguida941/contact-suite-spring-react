import { defineConfig, devices } from '@playwright/test';

const baseURL = process.env.CSP_BASE_URL ?? 'http://127.0.0.1:8080';
if (!['localhost', '127.0.0.1'].includes(new URL(baseURL).hostname)) {
  throw new Error('CSP browser checks require the disposable local application used by CI.');
}

export default defineConfig({
  testDir: './security-e2e',
  fullyParallel: false,
  workers: 1,
  retries: 0,
  forbidOnly: true,
  globalTimeout: 180_000,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  outputDir: 'test-results/csp',
  reporter: [
    ['line'],
    ['json', { outputFile: 'test-results/csp/results.json' }],
    ['html', { outputFolder: 'playwright-csp-report', open: 'never' }],
  ],
  use: {
    baseURL,
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    actionTimeout: 10_000,
    navigationTimeout: 15_000,
  },
  projects: [{ name: 'chromium', use: { ...devices['Desktop Chrome'] } }],
});
