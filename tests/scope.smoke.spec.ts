import { expect, test } from '@playwright/test'

test('SCOPE homepage loads and offers profile creation', async ({ page }) => {
  await page.emulateMedia({ reducedMotion: 'reduce' })
  await page.route('**/api/session/', route => route.fulfill({json:{user:null,csrfToken:'test'}}))
  await page.goto('/')

  await expect(page).toHaveTitle('SCOPE | Your learning universe')
  await expect(page.getByRole('link', { name: /Create your account/i })).toBeVisible()
})

for (const width of [390, 1440]) {
  test(`mission starts, finishes, and replays without a reload at ${width}px`, async ({ page }) => {
    await page.setViewportSize({width,height:900})
    await page.emulateMedia({reducedMotion:'no-preference'})
    await page.route('**/api/session/', route => route.fulfill({json:{user:null,csrfToken:'test'}}))
    const errors:string[]=[]
    page.on('pageerror',error=>errors.push(error.message))
    let documents=0
    page.on('request',request=>{if(request.isNavigationRequest()&&request.frame()===page.mainFrame())documents++})
    await page.goto('/')
    await expect(page.locator('.mission-running')).toBeVisible({timeout:15000})
    await page.evaluate(()=>{document.getAnimations().forEach(animation=>{if(Number.isFinite(animation.effect?.getTiming().iterations)){animation.pause();animation.currentTime=20999}})})
    await page.evaluate(()=>document.querySelector('.mission-film')!.getAnimations()[0].finish())
    await expect(page.locator('.mission-film')).toHaveCount(0)
    await expect(page.getByRole('button',{name:/Skip intro/})).toHaveCount(0)
    const rocket=await page.locator('.mission-rocket-button').boundingBox()
    const planet=await page.locator('.mission-planet').boundingBox()
    expect(planet!.y-(rocket!.y+rocket!.height)).toBeGreaterThan(12)
    await page.locator('.mission-rocket-button').click({force:true})
    await expect(page.locator('.mission-running')).toBeVisible()
    await page.getByRole('button',{name:/Skip intro/}).click()
    await expect(page.locator('.mission-film')).toHaveCount(0)
    expect(documents).toBe(1)
    expect(errors).toEqual([])
  })
}
