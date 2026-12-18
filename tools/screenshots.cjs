// Regenerates the README screenshots from a real run. Start the app on port 8000, then from the repository root:
//   NODE_PATH=.agents/node_modules node tools/screenshots.cjs [output folder]
// Uses local rules only, so it spends no model calls.
const path = require('node:path')
const fs = require('node:fs')
const { chromium } = require('playwright')
const OUT = path.resolve(process.argv[2] || path.join(__dirname, '..', 'docs', 'img'))

async function main() {
  fs.mkdirSync(OUT, { recursive: true })
  const browser = await chromium.launch({ channel: 'msedge', headless: true, args: ['--enable-unsafe-swiftshader'] })
  const page = await browser.newPage({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: 1 })
  page.setDefaultTimeout(60000)
  page.on('pageerror', e => { console.error('page error', e.message); process.exitCode = 1 })
  const shot = async name => { await page.waitForTimeout(900); await page.screenshot({ path: path.join(OUT, name + '.png') }); console.log(name) }
  try {
    await page.goto('http://localhost:8000/?lab')
    await page.click('#provider')
    await page.selectOption('#providerChoice', 'local')
    await page.click('[data-asset="plant"]')
    await page.click('#build')
    await page.click('#refine')
    await page.waitForFunction(() => document.querySelectorAll('.theories li').length >= 3)
    await shot('refine')
    await page.waitForSelector('.truth')
    await page.waitForFunction(() => !document.getElementById('run').disabled)
    await shot('twin')
    await page.selectOption('#case', 'bearing')
    await page.selectOption('#choice', { label: 'Pump 3' })
    await page.click('#run')
    await page.waitForSelector('#evidence')
    await page.click('#specTab')
    await shot('result')
    await page.click('#evidence')
    await page.click('#tamper')
    await page.waitForFunction(() => /Rejected/.test(document.getElementById('replayResult').textContent))
    await page.locator('#replayResult').scrollIntoViewIfNeeded()
    await shot('tamper')
    await page.click('#close')
    await page.click('#challengeOpen')
    await page.click('#chRun')
    await page.waitForSelector('#chResult .result')
    await page.locator('#challenge').evaluate(el => el.scrollIntoView({ block: 'start' }))
    await shot('speed')
  } finally { await browser.close() }
}
main().catch(e => { console.error(e); process.exitCode = 1 })
