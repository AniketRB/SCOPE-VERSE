import { expect, test } from '@playwright/test'

test('SCOPE homepage loads and offers profile creation', async ({ page }) => {
  await page.goto('/')

  await expect(page).toHaveTitle('SCOPE | Your learning universe')
  await expect(page.getByRole('link', { name: /Create your profile/i })).toBeVisible()
})
