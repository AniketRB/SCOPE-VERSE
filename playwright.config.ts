import { defineConfig, devices } from '@playwright/test'

export default defineConfig({
  testDir: './tests',
  fullyParallel: true,
  reporter: 'list',
  use: {
    baseURL: 'http://127.0.0.1:5176',
    ...devices['Desktop Chrome'],
    channel: process.env.CI ? undefined : 'chrome',
  },
  webServer: {
    command: `${process.platform === 'win32' ? 'npm.cmd' : 'npm'} --prefix frontend run dev -- --host 127.0.0.1 --port 5176 --strictPort --bypass-lock`,
    url: 'http://127.0.0.1:5176/',
    reuseExistingServer: false,
    timeout: 30_000,
  },
})
