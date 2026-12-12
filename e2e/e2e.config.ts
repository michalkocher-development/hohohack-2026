import type { E2EConfig } from 'e2e';
import { web } from '@e2e-dev/web';

// Testy strony komendy (frontend/). Serwer startuje sam, jeśli nie działa.
export default {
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
