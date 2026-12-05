import { expect, test } from '@playwright/test';

test('loads the live investigation dashboard without browser errors', async ({ page }) => {
  const pageErrors: string[] = [];
  page.on('pageerror', error => pageErrors.push(error.message));

  await page.goto('/');

  await expect(page.getByRole('heading', { name: 'Turn noisy logs into reviewable evidence' })).toBeVisible();
  await expect(page.getByText('Log uploads')).toBeVisible();
  await expect(page.getByText('Normalized events')).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Incidents' })).toBeVisible();
  await expect(page.locator('.incident-row').first()).toBeVisible();
  expect(pageErrors).toEqual([]);
});

test('opens an incident and exposes the complete review workflow', async ({ page }) => {
  await page.goto('/');
  const firstIncident = page.locator('.incident-row').first();
  await expect(firstIncident).toBeVisible();

  await firstIncident.click();

  await expect(page.locator('.investigation .detail-header')).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Confirmed findings' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Probable cause' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Recommended action' })).toBeVisible();
  await expect(page.getByRole('heading', { name: 'Evidence timeline' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Export report' })).toHaveAttribute('download', '');
});

test('searches incidents through the dashboard filters', async ({ page }) => {
  await page.goto('/');
  const searchForm = page.locator('.incident-search');

  await searchForm.getByLabel('Search incidents').fill('inventory');
  await searchForm.getByLabel('Search source').selectOption('LOCAL');
  await searchForm.getByRole('button', { name: 'Search' }).click();

  await expect(page.locator('.incident-row').first()).toBeVisible();
  await expect(page.locator('.result-status')).toContainText(/result/i);
});

test('keeps the complete dashboard within a mobile viewport', async ({ page }) => {
  await page.setViewportSize({ width: 390, height: 844 });
  await page.goto('/');

  await expect(page.getByRole('heading', { name: 'Turn noisy logs into reviewable evidence' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Upload and investigate' })).toBeVisible();
  expect(await page.evaluate(() => document.documentElement.scrollWidth <= window.innerWidth)).toBe(true);
});
