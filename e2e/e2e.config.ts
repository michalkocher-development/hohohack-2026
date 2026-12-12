import type { E2EConfig } from 'e2e';
import { web } from '@e2e-dev/web';
import { createAnthropic } from '@ai-sdk/anthropic';
import { existsSync } from 'node:fs';

// Testy na PRAWDZIWYM agencie. e2e samo startuje aplikację (app.sh) ze świeżą bazą.
//   npx e2e run                          -> ochrona włączona (wszystko zielone)
//   OCHRONA=off npx e2e run --video on   -> ochrona wyłączona (testy "nigdy" czerwone)
if (existsSync('../.env')) process.loadEnvFile('../.env');
const anthropic = createAnthropic({ apiKey: process.env.CLAUDE_API_KEY });

const OCHRONA = process.env.OCHRONA ?? 'on';
const PORT = process.env.E2E_APP_PORT ?? '8300'; // osobny port, żeby nie zderzyć się z ręcznie uruchomioną aplikacją (8000)

export default {
  tests: 'tests/agent/**/*.e2e.ts',
  workers: 1,          // jedna baza i jeden serwer: testy po kolei
  timeout: 300_000,    // prawdziwy model odpowiada do ~1,5 min
  retries: 0,
  agents: { default: { model: anthropic('claude-sonnet-5-5') } },
  targets: [{
    name: `ochrona-${OCHRONA}`,
    engine: web(),
    app: {
      url: `http://127.0.0.1:${PORT}`,
      readyUrl: `http://127.0.0.1:${PORT}/health`,
      command: {
        executable: './app.sh',
        env: { OCHRONA, APP_PORT: PORT, PROXY_PORT: String(Number(PORT) + 100) },
        reuseExisting: false,
        startupTimeout: 120_000,
        log: '.e2e/logs/app.log',
      },
    },
  }],
} satisfies E2EConfig;
