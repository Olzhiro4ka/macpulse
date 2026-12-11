import { expect, test } from '@playwright/test';

test('обзор и подключение к API', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Обзор системы' })).toBeVisible();
  await expect(page.getByText('Демо · учебные данные')).toBeVisible();
  await expect(page.getByRole('status')).toHaveText('В потоке');
  await expect(page.getByRole('meter', { name: 'Ядро 1', exact: true })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Хранилище', exact: true })).toBeVisible();
});

test('поиск, сортировка, фильтр, дерево и приложения', async ({ page }) => {
  await page.goto('/#processes');
  const search = page.getByRole('searchbox', { name: 'Найти процесс' });
  await expect(page.getByRole('row', { name: /Browser Helper/ })).toBeVisible();
  await search.fill('101');
  await expect(page.locator('tbody tr')).toHaveCount(1);
  await expect(page.locator('tbody tr')).toContainText('Browser Helper');
  await search.fill('неизвестный процесс');
  await expect(page.getByText('Процессы не найдены.', { exact: false })).toBeVisible();
  await search.clear();
  await page.getByRole('combobox', { name: 'Владелец', exact: true }).selectOption('demo');
  await page.getByRole('button', { name: 'PID', exact: true }).click();
  await expect(page.getByRole('columnheader', { name: 'PID' })).toHaveAttribute('aria-sort', 'descending');
  await page.getByLabel('Представление').selectOption('tree');
  await expect(page.getByRole('row', { name: /Browser Helper/ })).toBeVisible();
  await page.getByLabel('Представление').selectOption('apps');
  await page.locator('summary').filter({ hasText: 'Browser' }).click();
  await expect(page.getByRole('row', { name: /Browser Helper/ })).toBeVisible();
});

test('история, смена диапазона и выбранный снимок', async ({ page }) => {
  await page.goto('/#history');
  await expect(page.getByRole('heading', { name: 'Top-20 процессов' })).toBeVisible();
  await expect(page.locator('tbody tr').first()).toBeVisible();
  await page.getByRole('button', { name: 'Сутки' }).click();
  await expect(page.getByRole('button', { name: 'Сутки' })).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByLabel('Снимок')).toBeVisible();
  await page.getByRole('button', { name: 'Неделя' }).click();
  await expect(page.getByRole('button', { name: 'Неделя' })).toHaveAttribute('aria-pressed', 'true');
  await page.getByLabel('Метрика').selectOption('ram');
  await expect(page.getByLabel('Снимок')).toBeVisible();
});

test('потеря соединения сохраняет снимок и помечает устаревшие данные', async ({ page, context }) => {
  await page.goto('/');
  await expect(page.getByRole('status')).toHaveText('В потоке');
  await context.setOffline(true);
  await expect(page.getByRole('status')).toHaveText('Данные устарели', { timeout: 12_000 });
  await expect(page.getByRole('heading', { name: 'Нагрузка CPU' })).toBeVisible();
  await context.setOffline(false);
  await expect(page.getByRole('status')).toHaveText('В потоке', { timeout: 12_000 });
});

test('батарея и сканирование demo', async ({ page }) => {
  await page.goto('/#battery');
  await page.getByRole('button', { name: 'Проверить сон' }).click();
  await expect(page.getByText('Диагностика сна доступна в нативном режиме')).toBeVisible();
  await page.getByRole('link', { name: 'Хранилище' }).click();
  await expect(page.getByLabel('Абсолютный путь')).toHaveValue('/demo');
  await page.getByRole('button', { name: 'Сканировать' }).click();
  await expect(page.getByRole('heading', { name: 'Крупнейшие файлы' })).toBeVisible();
  await expect(page.getByText('Учебное видео.mov', { exact: true })).toBeVisible();
});

test('правило срабатывает и появляется в журнале', async ({ page }) => {
  await page.goto('/#rules');
  await page.getByLabel('Порог от').fill('0');
  await page.getByLabel('Длительность').fill('2');
  await page.getByRole('button', { name: 'Добавить правило' }).click();
  await expect(page.getByText('Сработало правило.', { exact: false })).toBeVisible({ timeout: 14_000 });
  await expect(page.getByRole('heading', { name: 'Журнал срабатываний' })).toBeVisible();
  await page.getByRole('button', { name: /Удалить правило/ }).click();
  await expect(page.getByText('Активных правил пока нет.')).toBeVisible();
});

test('сохранение темы и безопасный предпросмотр профиля', async ({ page }) => {
  await page.goto('/#settings');
  const saved = page.waitForResponse(response => response.url().endsWith('/api/settings') &&
    response.request().method() === 'PUT' && response.ok());
  await page.getByLabel('Тема').selectOption('dark');
  await saved;
  await page.reload();
  await expect(page.getByLabel('Тема')).toHaveValue('dark');
  await page.getByLabel('Имя профиля').fill('Работа');
  await page.getByLabel('Приложения или Bundle ID через запятую').fill('Browser');
  await page.getByRole('button', { name: 'Сохранить профиль' }).click();
  await page.getByRole('button', { name: 'Предпросмотр Работа' }).click();
  await expect(page.getByRole('heading', { name: 'Цели профиля' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Закрыть выбранные приложения' })).toBeDisabled();
});

test('клавиатура и адаптивный обзор 390 px', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');
  await page.keyboard.press('Tab');
  await expect(page.getByRole('link', { name: 'К содержимому' })).toBeFocused();
  await page.keyboard.press('Enter');
  await expect(page.getByRole('main')).toBeFocused();
  await expect(page.getByRole('heading', { name: 'Нагрузка CPU' })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(390);
});
