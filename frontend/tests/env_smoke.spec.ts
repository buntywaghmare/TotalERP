import { test, expect } from '@playwright/test';

test('environment smoke: data URL renders and evaluates', async ({ page }) => {
  await page.setContent('<main><h1>ERP Env Ready</h1></main>');
  await expect(page.locator('h1')).toHaveText('ERP Env Ready');
});
