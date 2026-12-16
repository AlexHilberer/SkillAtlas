// Opens every page of a running app, fails on console errors, failed requests or horizontal overflow.
// Usage: node e2e/smoke.mjs http://localhost:8020 [screenshot folder]     CHROME=/path/to/chrome overrides the browser.
import { chromium } from 'playwright-core'

const [base = 'http://localhost:8020', shots] = process.argv.slice(2)
const browser = await chromium.launch({ executablePath: process.env.CHROME || undefined, channel: process.env.CHROME ? undefined : 'chrome' })
const problems = []
const first = async path => (await (await fetch(base + path)).json())
const job = (await first('/api/jobs')).jobs[0]
const role = (await first('/api/filters')).roles[0]
const pages = { overview: '/', roles: `/roles?role_id=${role.id}`, jobs: '/jobs', profile: '/profile', companies: '/companies', review: '/review', settings: '/settings',
                ...(job && { job: `/jobs/${job.id}`, company: `/companies/${job.company_id}` }) }
for (const [device, viewport] of Object.entries({ desktop: { width: 1360, height: 900 }, phone: { width: 390, height: 844 } })) {
  const page = await browser.newPage({ viewport })
  page.on('console', m => m.type() === 'error' && problems.push(`${device} ${page.url()}: ${m.text()}`))
  page.on('pageerror', e => problems.push(`${device} ${page.url()}: ${e.message}`))
  for (const [name, path] of Object.entries(pages)) {
    await page.goto(base + path, { waitUntil: 'networkidle' })
    if (!await page.locator('h1').count()) problems.push(`${device} ${path}: no heading`)
    if (await page.evaluate(() => document.documentElement.scrollWidth > innerWidth)) problems.push(`${device} ${path}: scrolls sideways`)
    if (shots) await page.screenshot({ path: `${shots}/${device}-${name}.png`, fullPage: device === 'desktop' })
  }
  await page.close()
}
await browser.close()
console.log(problems.length ? problems.join('\n') : 'all pages fine')
process.exit(problems.length ? 1 : 0)
