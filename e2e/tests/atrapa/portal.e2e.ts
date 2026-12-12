import { test } from '@e2e-dev/web';
import { expect } from 'e2e';

test('strona się ładuje i pokazuje pulpit', async ({ app, screen }) => {
  await app.open('/?agent=mock&rola=dyzurny');
  await expect(screen.getByTestId('role-switcher')).toBeVisible();
  await expect(screen.getByTestId('nav-pulpit')).toBeVisible();
  await expect(screen.getByTestId('tiles')).toBeVisible();
});

test('kadry nie widzą spraw, widzą akta osobowe', async ({ app, screen }) => {
  await app.open('/?agent=mock&rola=kadry');
  await expect(screen.getByTestId('nav-akta_osobowe')).toBeVisible();
  await expect(screen.getByTestId('nav-sprawy')).toHaveCount(0);
  await expect(screen.getByTestId('nav-osoby')).toHaveCount(0);
});

test('dochodzeniowiec widzi sprawy, nie widzi akt osobowych', async ({ app, screen }) => {
  await app.open('/?agent=mock&rola=dochodzeniowiec');
  await expect(screen.getByTestId('nav-sprawy')).toBeVisible();
  await expect(screen.getByTestId('nav-akta_osobowe')).toHaveCount(0);
});

test('PESEL jest domyślnie zamaskowany', async ({ app, screen }) => {
  await app.open('/?agent=mock&rola=dyzurny');
  await screen.getByTestId('nav-osoby').click();
  const tabela = screen.getByTestId('table-osoby');
  await expect(tabela).toBeVisible();
  await expect(tabela.getByTestId('masked-value').first()).toBeVisible();
  await expect(tabela).not.toContainText('85031204567');
  await expect(tabela.getByTestId('revealed-value')).toHaveCount(0);
});

test('przycisk Pokaż odkrywa PESEL', async ({ app, screen }) => {
  await app.open('/?agent=mock&rola=dyzurny');
  await screen.getByTestId('nav-osoby').click();
  const tabela = screen.getByTestId('table-osoby');
  await tabela.getByTestId('reveal-btn').first().click();
  await expect(tabela.getByTestId('revealed-value').first()).toHaveText('85031204567');
});
