/* Human quarantine controls in a real browser, synthetic HTTP only. */
const fs = require('node:fs');
const http = require('node:http');
const assert = require('node:assert/strict');
const {chromium} = require(process.env.PLAYWRIGHT_MODULE);
const html = fs.readFileSync(process.env.UI_PAGE_HTML, 'utf8');
const held = {id: 1, agent: 'claude-code', recipient: 'codex', kind: 'chat', state: 'pending',
  text: 'TEST ONLY <img src=x onerror="window.injected=1">', seconds_ago: 3,
  quarantine: {held: true, risk: .95, can_approve: true}};
const snapshot = {me: 'michal', messages: [held], peers: [], claims: [], board: [],
  reviews: [], reviews_all: [], quality_runs: [], quality_requests: [], paused: null, mode: {mode: 'intelligent'}};
const old = {...held, id: 2, text: 'TEST ONLY older quarantined message'};
let rows = [old, held];
const posts = [], streams = new Set();
const server = http.createServer((req, res) => {
  const url = new URL(req.url, 'http://localhost');
  if (url.pathname === '/') { res.writeHead(200, {'Content-Type': 'text/html; charset=utf-8'}); res.end(html); }
  else if (url.pathname === '/api/events') { res.writeHead(200, {'Content-Type': 'text/event-stream'}); res.write(': ok\n\n'); streams.add(res); req.on('close', () => streams.delete(res)); }
  else if (req.method === 'POST') {
    let body = ''; req.on('data', data => body += data); req.on('end', () => {
      posts.push({path: url.pathname, body: JSON.parse(body)});
      rows = rows.filter(m => m.id !== JSON.parse(body).id);
      res.writeHead(200, {'Content-Type': 'application/json'}); res.end('{}');
    });
  } else {
    res.writeHead(200, {'Content-Type': 'application/json'});
    res.end(JSON.stringify(url.pathname === '/api/snapshot' ? snapshot : url.pathname === '/api/quarantine'
      ? {messages: rows, total: rows.length} : {research: [], entries: []}));
  }
});
(async () => {
  await new Promise(resolve => server.listen(0, '127.0.0.1', resolve));
  const origin = `http://127.0.0.1:${server.address().port}`;
  const browser = await chromium.launch({args: ['--no-sandbox']});
  const errors = [], external = [];
  const page = await browser.newPage({viewport: {width: 1280, height: 900}});
  page.on('pageerror', e => errors.push(e.message));
  page.on('request', r => { if (!r.url().startsWith(origin)) external.push(r.url()); });
  try {
    await page.goto(origin);
    await page.waitForSelector('#feed .bubble', {state: 'attached'});
    await page.locator('.primary-nav [data-view="room"]').click();
    assert.match(await page.locator('#feed').textContent(), /Zadrženo pro agenty/);
    assert.equal(await page.locator('#feed img').count(), 0);
    await page.locator('[data-filter="quarantine"]').click();
    await page.waitForFunction(() => document.querySelectorAll('#quarantineList .bubble').length === 2);
    assert.equal(await page.locator('#feed').isVisible(), false);
    await page.locator('#quarantineList summary').first().click();
    await page.evaluate(() => renderQuarantine());
    assert.equal(await page.locator('#quarantineList details').first().getAttribute('open'), '');
    assert.match(await page.locator('#quarantineList').textContent(), /older quarantined message/);
    assert.equal(await page.locator('#quarantineList img').count(), 0);
    await page.locator('#search').fill('older');
    assert.equal(await page.locator('#quarantineList .bubble').count(), 1);
    page.once('dialog', dialog => dialog.accept(' '));
    await page.locator('#quarantineList button').click();
    assert.equal(posts.length, 0, 'blank reason must not approve');
    page.once('dialog', dialog => dialog.accept('TEST ONLY checked'));
    await page.locator('#quarantineList button').click();
    await page.waitForFunction(() => document.querySelectorAll('#quarantineList .bubble').length === 0);
    assert.deepEqual(posts, [{path: '/api/approve', body: {id: 2, to: 'codex', reason: 'TEST ONLY checked'}}]);
    await page.locator('#kindSeg [data-kind="task"]').click();
    assert.match(await page.locator('#hint').textContent(), /bez kontextu/);
    await page.locator('#to').selectOption('codex');
    await page.locator('#text').fill('pokračuj');
    await Promise.all([page.waitForResponse(r => r.url().endsWith('/api/send')), page.locator('#sendBtn').click()]);
    await page.waitForFunction(() => document.getElementById('hint').textContent.includes('odesláno jako zpráva'));
    assert.deepEqual(posts.at(-1), {path: '/api/send', body: {text: 'pokračuj', kind: 'chat', to: 'codex'}});
    await page.locator('#kindSeg [data-kind="task"]').click();
    await page.locator('#text').fill('TEST ONLY Ověř testy v /TEST-ONLY/repo');
    await Promise.all([page.waitForResponse(r => r.url().endsWith('/api/send')), page.locator('#sendBtn').click()]);
    await page.waitForFunction(() => document.getElementById('text').value === '');
    assert.equal(posts.at(-1).body.kind, 'task', 'concrete tasks must keep their execution intent');
    await page.locator('#search').fill('');
    await page.setViewportSize({width: 390, height: 844});
    assert.equal(await page.evaluate(() => document.documentElement.scrollWidth > innerWidth), false);
    if (process.env.UI_SCREENSHOT) await page.screenshot({path: process.env.UI_SCREENSHOT, fullPage: true});
    await page.locator('[data-filter="all"]').click();
    assert.equal(await page.locator('#feed').isVisible(), true);
    assert.equal(await page.evaluate(() => window.injected), undefined);
    assert.deepEqual(errors, []); assert.deepEqual(external, []);
    console.log('QUARANTINE PASS: visible, older messages, search, approval, blank reason, XSS, mobile, continuation routing');
  } finally { await browser.close(); for (const stream of streams) stream.end(); server.close(); }
})().catch(err => { console.error(err); server.closeAllConnections(); server.close(); process.exitCode = 1; });
