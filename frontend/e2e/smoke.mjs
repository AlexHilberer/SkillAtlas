// Opens both pages, every deep dive tab, the job panel and every settings tab of a running app, at desktop and phone width.
// Fails on console errors, failed requests, missing content or sideways scrolling. Only retires a job and takes it back.
// Usage: node e2e/smoke.mjs http://localhost:8020 [screenshot folder]     CHROME=/path/to/chrome overrides the browser.
import { chromium } from 'playwright-core'

const [base = 'http://localhost:8020', shots] = process.argv.slice(2)
const TABS = { Skills: 'How skills connect', 'My fit': 'What to learn next', Market: 'Platforms by industry', Conditions: 'Languages',
               History: 'Number of postings over the years', Jobs: 'All jobs', Pipeline: 'How the data is made' }
const browser = await chromium.launch({ executablePath: process.env.CHROME || undefined, channel: process.env.CHROME ? undefined : 'chrome' })
const problems = []
for (const [device, viewport] of Object.entries({ desktop: { width: 1440, height: 900 }, phone: { width: 390, height: 844 } })) {
  const context = await browser.newContext({ viewport })
  const problem = text => problems.push(`${device}: ${text}`)
  const open = async (url, options) => {
    const page = options ? await (await browser.newContext({ viewport, ...options })).newPage() : await context.newPage()
    page.setDefaultTimeout(9000)
    page.on('console', m => m.type() === 'error' && problem(`${page.url()} ${m.text()}`))
    page.on('pageerror', e => problem(`${page.url()} ${e.message}`))
    page.on('response', r => r.status() >= 400 && problem(`${r.status()} ${r.url()}`))
    await page.goto(base + url)
    return page
  }
  const check = async name => {
    await page.waitForLoadState('networkidle')
    await page.waitForTimeout(1600)
    if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) problem(`${name} scrolls sideways`)
    if (shots) await page.screenshot({ path: `${shots}/${device}-${name}.png`, fullPage: !name.startsWith('panel') })
  }
  const step = async (name, action) => { try { await action() } catch (e) { problem(`${name}: ${e.message.split('\n')[0]}`) } }
  const intro = () => page.getByRole('img', { name: /^Zoom from the globe/ })
  const number = async () => Number(await page.locator('h1 span').first().getAttribute('aria-label'))
  const showFilters = async () => { if (device === 'phone') await page.getByRole('button', { name: /^Filters/ }).click() }

  let page = await open('/')
  await step('intro', async () => {
    await intro().waitFor()
    await page.mouse.click(5, 5)
    await intro().waitFor({ state: 'detached' })
    await page.getByRole('heading', { name: 'Top 5 to apply to' }).waitFor()
    await check('overview')
    await page.reload()
    await page.getByRole('heading', { name: 'Top 5 to apply to' }).waitFor()
    if (await intro().count()) problem('the intro plays twice in one session')
    await page.getByRole('link', { name: 'Deep dive', exact: true }).click()
    await page.getByRole('heading', { name: 'How skills connect' }).waitFor()
    await page.getByRole('link', { name: 'Overview', exact: true }).click()
    await page.getByRole('heading', { name: 'Top 5 to apply to' }).waitFor()
    if (await intro().count()) problem('the intro plays again after navigating back')
    await page.getByRole('button', { name: 'Play the intro again' }).click()
    await intro().waitFor()
    await page.keyboard.press('Enter')
    await intro().waitFor({ state: 'detached' })
    await page.waitForTimeout(300)
    if (await intro().count()) problem('skipping with Enter starts the intro again')
    await page.getByRole('button', { name: 'Play the intro again' }).click()
    await intro().waitFor()
    await intro().waitFor({ state: 'detached' })
  })
  await step('unusable filters', async () => {
    await page.getByRole('link', { name: 'Deep dive', exact: true }).click()
    await page.waitForURL(/deep-dive/)
    await page.goto(`${base}/?days=0&sites=%5B%22monster%22%5D`)
    await page.waitForURL(url => !url.search.includes('monster'))
    await page.getByRole('heading', { name: 'Top 5 to apply to' }).waitFor()
    await page.goBack()
    await page.waitForURL(/deep-dive/, { timeout: 4000 })
    await page.goto(`${base}/`)
    await page.getByRole('heading', { name: 'Top 5 to apply to' }).waitFor()
  })
  await step('replay', async () => {
    await page.getByRole('button', { name: /^Play \d+ days/ }).click()
    await page.getByText(/until \d+ \w+ \d{4}/).waitFor()
    await page.getByRole('button', { name: 'Pause the replay' }).click()
    await page.getByRole('slider', { name: 'Show jobs posted until this day' }).press('End')
    await page.getByText(/in the last \d+ days/).first().waitFor()
  })
  await step('filter is shared and remembered', async () => {
    const before = await number()
    await showFilters()
    await page.getByRole('button', { name: /^Languages/ }).click()
    const all = page.getByRole('checkbox', { name: 'Select all', exact: true })
    if (!await all.isChecked()) problem('"Select all" is not ticked at the start')
    await all.uncheck()
    await page.getByRole('checkbox', { name: /^English/ }).check()
    await page.getByRole('button', { name: 'Languages: English' }).waitFor()
    await page.keyboard.press('Escape')
    await page.waitForFunction(old => Number(document.querySelector('h1 span').getAttribute('aria-label')) < old, before)
    await check('filtered')
    for (const tab of ['Deep dive', 'Pipeline', 'Jobs']) {
      await page.getByRole('link', { name: tab, exact: true }).click()
      await page.getByRole('button', { name: 'Remove filter English' }).waitFor()
    }
    await page.close()
    page = await open('/')
    await page.keyboard.press('Escape')
    await page.getByRole('button', { name: 'Remove filter English' }).waitFor()
    await page.getByRole('button', { name: 'Reset', exact: true }).click()
    await page.waitForFunction(old => Number(document.querySelector('h1 span').getAttribute('aria-label')) === old, before)
    await page.reload()
    await page.getByRole('heading', { name: 'Top 5 to apply to' }).waitFor()
    if (await page.getByRole('button', { name: 'Remove filter English' }).count()) problem('a reset filter came back')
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
  await step('deep dive', async () => {
    await page.getByRole('link', { name: 'Deep dive', exact: true }).click()
    for (const [tab, heading] of Object.entries(TABS)) {
      await page.getByRole('navigation', { name: 'Deep dive' }).getByRole('link', { name: tab, exact: true }).click()
      await page.getByRole('heading', { name: heading }).waitFor()
      await check(`tab-${tab.toLowerCase().replace(' ', '-')}`)
    }
  })
  await step('settings', async () => {
    await page.getByRole('button', { name: /^Settings/ }).click()
    for (const tab of ['My profile', 'Companies', 'Searches', 'Review']) {
      await page.getByRole('tab', { name: tab }).click()
      await check(`panel-${tab.toLowerCase().replace(' ', '-')}`)
    }
  })
  await page.close()
  page = await open('/', { reducedMotion: 'reduce' })
  await step('reduced motion', async () => {
    await page.getByRole('button', { name: /^Luxembourg: \d+ jobs/ }).waitFor()
    if (await intro().count()) problem('the intro plays although motion is reduced')
  })
  await page.close()
}
await browser.close()
console.log(problems.length ? problems.join('\n') : 'all pages fine')
process.exit(problems.length ? 1 : 0)
