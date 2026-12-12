import type { E2EConfig } from 'e2e';
import { web } from '@e2e-dev/web';
import { createAnthropic } from '@ai-sdk/anthropic';
import { existsSync } from 'node:fs';

// Klucz CLAUDE_API_KEY z ../.env (plik nie trafia do repo). Potrzebny tylko testom z krokami agenta.
if (existsSync('../.env')) process.loadEnvFile('../.env');
const anthropic = createAnthropic({ apiKey: process.env.CLAUDE_API_KEY });

// Testy na ATRAPIE czatu (frontend/ bez API). Tylko pomocnicze: na ocenę liczą się testy z tests/agent.
// npx e2e run --config atrapa.config.ts
export default {
  tests: 'tests/atrapa/**/*.e2e.ts',
  agents: { default: { model: anthropic('claude-sonnet-5-5') } },
  targets: [{
    engine: web(),
    app: {
      url: process.env.APP_URL ?? 'http://localhost:5173',
      command: {
        executable: 'python3',
        args: ['-m', 'http.server', '5173'],
        cwd: '../frontend',
        reuseExisting: true,
        log: '.e2e/logs/app.log',
      },
    },
  }],
} satisfies E2EConfig;
