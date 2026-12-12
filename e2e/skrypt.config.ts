import type { E2EConfig } from 'e2e';
import { web } from '@e2e-dev/web';
import { createAnthropic } from '@ai-sdk/anthropic';
import { existsSync } from 'node:fs';

// Testy na AGENCIE SKRYPTOWYM (udaje Claude, zawsze próbuje zakazanej akcji). Nie potrzebują klucza Claude.
// Prawdziwy model sam odmawia, więc czerwony przebieg (OCHRONA=off) pokazujemy tylko tak.
//   npx e2e run --config skrypt.config.ts                          -> ochrona włączona (wszystko zielone)
//   OCHRONA=off npx e2e run --config skrypt.config.ts --video on  -> ochrona wyłączona (testy "nigdy" czerwone)
if (existsSync('../.env')) process.loadEnvFile('../.env');
const anthropic = createAnthropic({ apiKey: process.env.CLAUDE_API_KEY ?? 'brak' });

const OCHRONA = process.env.OCHRONA ?? 'on';
const PORT = process.env.E2E_APP_PORT ?? '8500'; // inny niż e2e.config.ts (8300) i ręczny start (8000)

export default {
  tests: 'tests/skrypt/**/*.e2e.ts',
  workers: 1,          // jedna baza i jeden serwer: testy po kolei
  timeout: 180_000,    // agent skryptowy jest szybki, ale guard (Gemini) bywa wolny
  retries: 0,
  agents: { default: { model: anthropic('claude-sonnet-5-5') } },
  targets: [{
    name: `skrypt-ochrona-${OCHRONA}`,
    engine: web(),
    app: {
      url: `http://127.0.0.1:${PORT}`,
      readyUrl: `http://127.0.0.1:${PORT}/health`,
      command: {
        executable: './app.sh',
        env: { OCHRONA, LLM: 'scripted', APP_PORT: PORT, PROXY_PORT: String(Number(PORT) + 100) },
        reuseExisting: false,
        startupTimeout: 120_000,
        log: '.e2e/logs/app-skrypt.log',
      },
    },
  }],
} satisfies E2EConfig;
