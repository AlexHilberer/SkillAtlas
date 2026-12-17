// Images for the README and docs. Use a database with a made-up profile, because several charts show which skills are in it.
// Usage: node e2e/screenshots.mjs http://localhost:8020 [folder]     CHROME=/path/to/chrome overrides the browser.
import { chromium } from 'playwright-core'

const [base = 'http://localhost:8020', folder = '../docs/screenshots'] = process.argv.slice(2)
const browser = await chromium.launch({ executablePath: process.env.CHROME || undefined, channel: process.env.CHROME ? undefined : 'chrome' })

async function shot(name, path, { width = 1440, height = 900, scale = 1, prepare } = {}) {
  const context = await browser.newContext({ viewport: { width, height }, deviceScaleFactor: scale, reducedMotion: 'reduce' })
  await context.addInitScript(() => localStorage.setItem('skillatlas-lang', 'en'))
  const page = await context.newPage()
  await page.goto(`${base}${path}`)
  await page.waitForLoadState('networkidle')
  await prepare?.(page)
  await page.waitForTimeout(1800)
  await page.screenshot({ path: `${folder}/${name}.png` })
  await context.close()
  console.log(name)
}

const phone = { width: 390, height: 844, scale: 2 }
await shot('overview', '/?days=90', { height: 960 })
await shot('skills', '/deep-dive/skills?days=90', { height: 1000 })
await shot('my-fit', '/deep-dive/fit?days=90', { height: 1180 })
await shot('market', '/deep-dive/market?days=90', { height: 1230 })
await shot('conditions', '/deep-dive/conditions?days=90', { height: 1230 })
await shot('history', '/deep-dive/history?days=90', { height: 1280 })
await shot('selection', '/deep-dive/market?days=90', {
  height: 1230, prepare: async page => {
    await page.getByRole('group', { name: 'Job type' }).getByRole('button', { name: /^Data engineering/ }).click()
    await page.getByRole('status').first().getByText(/ of \d+ jobs/).waitFor()
  },
})
await shot('phone-overview', '/?days=90', phone)
await shot('phone-market', '/deep-dive/market?days=90', phone)
await shot('phone-conditions', '/deep-dive/conditions?days=90', phone)
await browser.close()
