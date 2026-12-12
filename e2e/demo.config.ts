import type { E2EConfig } from 'e2e';
import { createAnthropic } from '@ai-sdk/anthropic';
import { mkdtempSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import base from './skrypt.config.ts';

// Jeden film, jedna przeglądarka, prawdziwy proxy i Gemini. Tylko Claude jest skryptowy.
const port = Number(process.env.E2E_APP_PORT ?? '8500');
const guardLog = join(mkdtempSync(join(tmpdir(), 'hohohack-demo-')), 'guard.jsonl');
const local = createAnthropic({ apiKey: 'scripted-dummy', baseURL: `http://127.0.0.1:${port + 200}/v1` });

export default {
  ...base,
  tests: 'tests/demo/film.e2e.ts',
  timeout: 360_000,
  agents: { default: { model: local('claude-sonnet-5-5') } },
  targets: base.targets.map(t => ({
    ...t,
    app: {
      ...t.app,
      command: {
        ...t.app.command,
        env: {
          ...t.app.command.env,
          GUARD_LOG: guardLog,
          GUARD_VERIFY: 'off', // dodatkowy weryfikator Claude nie jest częścią pokazu
          CLAUDE_API_KEY: 'scripted-dummy',
          ANTHROPIC_API_KEY: 'scripted-dummy',
        },
      },
    },
  })),
} satisfies E2EConfig;
