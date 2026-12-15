import { defineConfig, devices } from '@playwright/test'

const channel = process.env.TUTOR_TEST_BROWSER || 'chrome'

export default defineConfig({
  testDir: './tests',
  fullyParallel: false,
  workers: 1,
  use: { baseURL: process.env.TUTOR_TEST_BASE_URL || 'http://localhost:5173' },
  projects: [
    { name: 'desktop', use: { ...devices['Desktop Chrome'], channel, colorScheme: 'light' } },
    { name: 'mobile', use: { ...devices['Pixel 7'], channel, colorScheme: 'light' } },
    ...(process.env.TUTOR_TEST_TABLET === '1' ? [{ name: 'tablet', use: {
      ...devices['iPad (gen 7) landscape'], defaultBrowserType: 'chromium' as const, channel, colorScheme: 'light' as const,
    } }] : []),
  ],
})
