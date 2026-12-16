// Opens both pages, the job panel and every settings tab of a running app, at desktop and phone width.
// Fails on console errors, failed requests, missing content or sideways scrolling. Only retires a job and takes it back.
// Usage: node e2e/smoke.mjs http://localhost:8020 [screenshot folder]     CHROME=/path/to/chrome overrides the browser.
import { chromium } from 'playwright-core'

const [base = 'http://localhost:8020', shots] = process.argv.slice(2)
const browser = await chromium.launch({ executablePath: process.env.CHROME || undefined, channel: process.env.CHROME ? undefined : 'chrome' })
const problems = []
for (const [device, viewport] of Object.entries({ desktop: { width: 1440, height: 900 }, phone: { width: 390, height: 844 } })) {
  const page = await browser.newPage({ viewport })
  page.setDefaultTimeout(8000)
  const problem = text => problems.push(`${device} ${page.url()}: ${text}`)
  page.on('console', m => m.type() === 'error' && problem(m.text()))
  page.on('pageerror', e => problem(e.message))
  page.on('response', r => r.status() >= 400 && problem(`${r.status()} ${r.url()}`))
  const check = async name => {
    await page.waitForLoadState('networkidle')
    await page.waitForTimeout(1600)
    if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) problem('scrolls sideways')
    if (shots) await page.screenshot({ path: `${shots}/${device}-${name}.png`, fullPage: !name.startsWith('panel') })
  }
  const step = async (name, action) => { try { await action() } catch (e) { problem(`${name}: ${e.message.split('\n')[0]}`) } }

  await step('overview', async () => { await page.goto(base); await page.getByRole('heading', { name: 'Top 5 to apply to' }).waitFor(); await check('overview') })
  await step('industry filter', async () => {
    await page.getByRole('button', { name: /^Industries/ }).click()
    for (const i of [0, 1]) await page.locator('input[type=checkbox]').nth(i).check()
    await page.getByRole('button', { name: 'Industries: 2 selected' }).waitFor()
    await page.getByRole('button', { name: 'Clear selection' }).click()
    await page.keyboard.press('Escape')
  })
  await step('job panel', async () => {
    const jobs = page.locator('ol.divide-y > li')
    await jobs.first().getByRole('button').click()
    const panel = page.getByRole('dialog', { name: 'Job details' })
    await panel.getByRole('heading', { name: 'Full description' }).waitFor()
    if (!/^https?:/.test(await panel.getByRole('link', { name: /^Open on/ }).first().getAttribute('href'))) problem('no link to the original ad')
    await check('panel-job')
    await panel.getByRole('button', { name: /^Retire/ }).click()
    await panel.getByRole('button', { name: 'Undo retire' }).click()
    await panel.getByRole('button', { name: /^Retire/ }).waitFor()
    await page.keyboard.press('Escape')
    await panel.waitFor({ state: 'detached' })
  })
  await step('deep dive', async () => { await page.goto(`${base}/deep-dive`); await page.getByRole('heading', { name: 'How skills connect' }).waitFor(); await check('deepdive') })
  await step('settings', async () => {
    await page.getByRole('button', { name: /^Settings/ }).click()
    for (const tab of ['My profile', 'Companies', 'Searches', 'Review']) {
      await page.getByRole('tab', { name: tab }).click()
      await check(`panel-${tab.toLowerCase().replace(' ', '-')}`)
    }
  })
  await page.close()
}
await browser.close()
console.log(problems.length ? problems.join('\n') : 'all pages fine')
process.exit(problems.length ? 1 : 0)
