import { defineConfig } from '@playwright/test'
export default defineConfig({
  testDir: 'tests',
  workers: 2,
  webServer: {
    reuseExistingServer: true,
    command:
      'node node_modules/vite/bin/vite.js preview --host 127.0.0.1 --port 4191 --strictPort',
    url: 'http://127.0.0.1:4191',
  },
  use: { baseURL: 'http://127.0.0.1:4191', channel: 'chrome' },
  projects: [
    { name: 'desktop', use: { viewport: { width: 1440, height: 960 } } },
    { name: 'mobile', use: { viewport: { width: 375, height: 812 } } },
  ],
})
