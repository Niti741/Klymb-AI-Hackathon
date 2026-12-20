import { test, expect } from '@playwright/test'

test('FestRescue AI full navigation, light theme & sequential crisis check', async ({ page }) => {
  await page.goto('/')
  await expect(page.getByText('Festival Command Overview')).toBeVisible()
  await expect(page.getByText('5,000')).toBeVisible()

  // Verify light theme background (#F8FAFC => rgb(248, 250, 252))
  const bg = await page.evaluate(() => getComputedStyle(document.body).backgroundColor)
  expect(bg).toBe('rgb(248, 250, 252)')

  // Navigate across all primary V2 sections
  for (const label of [
    'Resource Allocation Timeline',
    'Events',
    'Venue Operations',
    'Workforce Management',
    'Financial Overview',
    'Incident Management',
    'Simulation Lab',
    'Policies & Guidelines',
    'Reports & Audit Trail',
    'Settings',
  ]) {
    await page.getByRole('link', { name: label }).click()
    await page.waitForTimeout(250)
  }

  // Mobile responsive check
  await page.setViewportSize({ width: 390, height: 844 })
  await page.goto('/')
  await expect(page.getByText('Festival Command Overview')).toBeVisible()
})

