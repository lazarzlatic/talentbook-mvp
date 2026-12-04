// Smoke test in a real browser (NFR-08 + main flows of FR-08/FR-09/FR-10).
// Needs the app running (docker compose up) and once: npx playwright install chromium
//   E2E_PASSWORD=<SEED_PASSWORD> npm run e2e
// Screenshots go to e2e/out/. Exit code 1 on any failed check.
import { mkdirSync } from 'node:fs'
import { chromium } from 'playwright'

const BASE = process.env.BASE_URL ?? 'http://localhost:8080'
const EMAIL = process.env.E2E_EMAIL ?? 'alfa.admin1@talentbook.local'
const PASSWORD = process.env.E2E_PASSWORD
const CODE = process.env.E2E_CODE ?? 'C34'
if (!PASSWORD) { console.error('Set E2E_PASSWORD (the SEED_PASSWORD from .env).'); process.exit(2) }

const out = new URL('./out/', import.meta.url).pathname
mkdirSync(out, { recursive: true })
const failures = []
const check = (ok, msg) => { console.log(`${ok ? '✓' : '✗'} ${msg}`); if (!ok) failures.push(msg) }

const browser = await chromium.launch()
for (const [name, width] of [['desktop', 1280], ['mobile', 360]]) {
  const page = await browser.newPage({ viewport: { width, height: 900 } })
  const errors = []
  page.on('console', (m) => m.type() === 'error' && errors.push(m.text()))
  const noHorizontalScroll = async (what) => {
    const sw = await page.evaluate(() => document.documentElement.scrollWidth)
    check(sw <= width, `${name}: ${what} without horizontal scroll (${sw}px)`)
  }

  await page.goto(BASE + '/')
  await page.fill('input[type=email]', EMAIL)
  await page.fill('input[type=password]', PASSWORD)
  await page.click('button[type=submit]')
  await page.getByLabel('Indikacija (MKB-10) *').waitFor()

  // FR-08 Nađi tim
  await page.getByLabel('Indikacija (MKB-10) *').fill(CODE)
  await page.getByRole('option').first().click()
  await page.getByRole('button', { name: 'Traži' }).click()
  await page.getByText(/centar(a)? za /).waitFor()
  const cards = await page.getByRole('button', { name: 'Prikaži razbijen skor' }).count()
  check(cards > 0, `${name}: "Nađi tim" ${CODE} returns sites (${cards} on the page)`)
  await noHorizontalScroll('result cards')
  await page.screenshot({ path: `${out}find-${name}.png`, fullPage: true })
  if (cards > 0) {
    await page.getByRole('button', { name: 'Prikaži razbijen skor' }).first().click()
    await page.getByText('Pacijenti', { exact: true }).waitFor()
    check(true, `${name}: score breakdown opens`)
    await page.screenshot({ path: `${out}breakdown-${name}.png` })
    await page.keyboard.press('Escape')
  }

  // FR-10 uži izbor
  if (name === 'desktop' && cards > 0) {
    await page.getByRole('button', { name: 'Uži izbor' }).first().click()
    await page.getByLabel('Novi uži izbor').check()
    await page.getByLabel('Naziv *').fill(`E2E ${new Date().toISOString().slice(0, 16)}`)
    await page.getByRole('button', { name: 'Dodaj', exact: true }).click()
    await page.getByRole('button', { name: 'Otvori' }).click()
    await page.getByRole('button', { name: 'Izvezi CSV' }).waitFor()
    const [download] = await Promise.all([page.waitForEvent('download'), page.getByRole('button', { name: 'Izvezi CSV' }).click()])
    check(download.suggestedFilename().endsWith('.csv'), `${name}: shortlist CSV downloads (${download.suggestedFilename()})`)
  }
  await page.goto(BASE + '/shortlists')
  await page.getByText('Uži izbori').first().waitFor()
  await noHorizontalScroll('shortlists')

  // FR-09 search by role
  await page.goto(BASE + '/people?role=CRC&gcp_valid=true')
  await page.getByText('Pronađeno:').waitFor()
  check(await page.getByText(/^CRC · /).count() > 0, `${name}: people search by role shows current site and role`)
  await noHorizontalScroll('people search')
  await page.screenshot({ path: `${out}people-${name}.png` })

  check(errors.length === 0, `${name}: no console errors${errors.length ? ': ' + errors[0].slice(0, 160) : ''}`)
  await page.close()
}
await browser.close()
console.log(failures.length ? `\n${failures.length} check(s) failed` : '\nAll checks passed')
process.exit(failures.length ? 1 : 0)
