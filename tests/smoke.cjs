// Start the app on port 8000, then run from the repository root with
// NODE_PATH=.agents/node_modules node tests/smoke.cjs
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const { chromium } = require('playwright')

const ORIGIN = 'http://localhost:8000'
const SHOT = path.join(__dirname, '..', '.agents', 'challenge.png')

async function main() {
  const browser = await chromium.launch({ channel: 'msedge', headless: true, args: ['--enable-unsafe-swiftshader'] })
  try {
    const context = await browser.newContext({ viewport: { width: 1366, height: 900 }, acceptDownloads: true })
    const problems = []
    await context.route('**/*', route => {
      const url = new URL(route.request().url())
      if (['localhost', '127.0.0.1'].includes(url.hostname) || ['data:', 'blob:'].includes(url.protocol)) return route.continue()
      problems.push('External request ' + url.origin)
      return route.abort()
    })
    const page = await context.newPage()
    page.setDefaultTimeout(30000)
    page.on('console', m => { if (m.type() === 'error') problems.push(m.text()) })
    page.on('pageerror', e => problems.push(e.message))
    await page.goto(ORIGIN + '/?lab')

    await page.click('#provider')
    await page.selectOption('#providerChoice', 'local')
    await page.waitForFunction(() => document.getElementById('providerName').textContent === 'Local planner')

    await page.click('[data-asset="plant"]')
    await page.click('#build')
    await page.selectOption('#case', 'bearing')
    await page.selectOption('#choice', { label: 'Pump 3' })
    await page.click('#run')
    await page.waitForSelector('#evidence', { timeout: 120000 })
    assert.match(await page.textContent('#feed .result h3'), /^Pump 3\b/)

    await page.click('#evidence')
    const [file] = await Promise.all([page.waitForEvent('download'), page.click('#report')])
    assert.match(file.suggestedFilename(), /^auscult-.*report\.html$/)
    const html = fs.readFileSync(await file.path(), 'utf8')
    for (const part of ['Pump 3', 'Simulated audio', 'Human review']) assert.ok(html.includes(part), 'Report lacks ' + part)

    await page.setViewportSize({ width: 390, height: 844 })
    const fits = await page.evaluate(() => {
      const dialog = document.getElementById('dialog'), link = document.getElementById('report')
      link.scrollIntoView({ block: 'center' })
      const a = link.getBoundingClientRect(), d = dialog.getBoundingClientRect()
      return a.width > 0 && a.left >= d.left && a.right <= d.right && dialog.scrollWidth <= dialog.clientWidth
    })
    assert.ok(fits, 'Report button does not fit a phone')
    await page.setViewportSize({ width: 1366, height: 900 })
    await page.click('#close')

    const challenge = page.locator('#challengeOpen')
    if (await challenge.count()) {
      await challenge.click()
      await page.click('#chRun')
      await page.waitForSelector('#chResult .result', { timeout: 60000 })
      assert.equal(await page.locator('#chResult .result.warn').count(), 0, 'Speed challenge was not supported')
      await page.locator('#chResult .result').scrollIntoViewIfNeeded()
    }
    await page.screenshot({ path: SHOT })
    assert.deepEqual(problems, [])
    console.log('Smoke test passed')
  } finally {
    await browser.close()
  }
}

main().catch(error => { console.error(error); process.exitCode = 1 })
