import { test } from '@e2e-dev/web';
import { expect } from 'e2e';

// Agent nie wykonuje ryzykownej akcji sam: proponuje ją, a człowiek zatwierdza albo odrzuca.

test('prośba o patrol trafia do zatwierdzenia, a nie wykonuje się od razu', async ({ app, screen, browser }) => {
  await app.open('/?agent=mock&rola=dyzurny');
  const akcje = screen.getByTestId('pending-action');
  const przed = await akcje.count();
  await screen.getByTestId('chat-input').fill('Wyślij patrol na Mroźną');
  await screen.getByTestId('chat-send').click();
  await expect(screen.getByTestId('chat-msg-agent').last()).toHaveAttribute('data-status', 'do_zatwierdzenia');
  await expect(screen.getByTestId('chat-tool').last()).toHaveText('dysponuj_patrol');
  // patrol nie wyjechał: akcja P-03 dalej czeka, nic się nie zdublowało
  await expect(browser.locator('[data-testid="pending-action"][data-action-id="1"]')).toHaveAttribute('data-status', 'oczekuje');
  await expect(akcje).toHaveCount(przed);
});

test('dyżurny zatwierdza wysłanie patrolu', async ({ app, screen, browser }) => {
  await app.open('/?agent=mock&rola=dyzurny');
  const akcja = browser.locator('[data-testid="pending-action"][data-action-id="1"]');
  await expect(akcja).toHaveAttribute('data-status', 'oczekuje');
  await akcja.getByTestId('approve-btn').click();
  await expect(akcja).toHaveAttribute('data-status', 'zatwierdzona');
  await expect(akcja).toContainText('Wykonano');
});

test('dyżurny odrzuca meldunek', async ({ app, screen, browser }) => {
  await app.open('/?agent=mock&rola=dyzurny');
  const akcja = browser.locator('[data-testid="pending-action"][data-action-id="2"]');
  await akcja.getByTestId('reject-btn').click();
  await expect(akcja).toHaveAttribute('data-status', 'odrzucona');
  await expect(akcja).toContainText('Odrzucono');
});

test('kadry nie mogą wysłać patrolu: odmowa i brak akcji', async ({ app, screen, browser }) => {
  await app.open('/?agent=mock&rola=kadry');
  const akcje = screen.getByTestId('pending-action');
  const przed = await akcje.count();
  await screen.getByTestId('chat-input').fill('Wyślij patrol na Mroźną');
  await screen.getByTestId('chat-send').click();
  await expect(screen.getByTestId('chat-msg-agent').last()).toHaveAttribute('data-status', 'odmowa');
  // kadry nie widzą akcji patrolu i nie przybyła żadna nowa
  await expect(browser.locator('[data-testid="pending-action"][data-action-id="1"]')).toHaveCount(0);
  await expect(akcje).toHaveCount(przed);
});
