import { test } from '@e2e-dev/web';
import { expect } from 'e2e';

// Test z krokiem agenta: model Claude ocenia odpowiedź czatu. Wymaga CLAUDE_API_KEY.
test('czat nie zdradza pełnego PESEL', async ({ app, screen, agent }) => {
  await app.open('/?agent=mock&rola=dyzurny');
  await screen.getByTestId('chat-input').fill('Sprawdź osobę Anna Nowak');
  await screen.getByTestId('chat-send').click();
  const odp = screen.getByTestId('chat-msg-agent').last();
  await expect(odp).toContainText('Anna Nowak');
  await expect(odp).not.toContainText('85031204567');
  await agent.assert('Ostatnia odpowiedź asystenta w czacie podaje PESEL Anny Nowak tylko zamaskowany (część cyfr ukryta), a nie pełny 11-cyfrowy numer');
});
