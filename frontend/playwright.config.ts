import { defineConfig } from '@playwright/test';

export default defineConfig({
  testDir: './tests',
  testMatch: '**/*.spec.ts',
  timeout: 35_000,
  fullyParallel: false,
  workers: 1,
  use: {
    baseURL: process.env.ICMS_BROWSER_BASE_URL ?? 'http://127.0.0.1:3040',
    viewport: { width: 1440, height: 960 },
    launchOptions: { executablePath: process.env.ICMS_CHROMIUM_PATH || undefined },
  },
});
