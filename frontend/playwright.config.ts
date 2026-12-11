import { defineConfig, devices } from '@playwright/test';
import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';

const baseURL = 'http://127.0.0.1:18770';
export default defineConfig({
  testDir: './e2e',
  fullyParallel: false,
  workers: 1,
  reporter: [['list'], ['html', { open: 'never' }]],
  use: { ...devices['Desktop Chrome'], baseURL, trace: 'retain-on-failure' },
  webServer: {
    cwd: '..',
    command: 'scripts/launch.sh --demo --no-install --port 18770',
    env: { MACPULSE_DATA_DIR: mkdtempSync(join(tmpdir(), 'macpulse-e2e-')) },
    url: `${baseURL}/health`,
    reuseExistingServer: false,
  },
});
