/* Synthetic task actions; no browser, network, or live Agent Lease state. */
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const assert = require('node:assert/strict');
const jsDir = path.join(__dirname, '../../src/agent_lease_mcp/web/js');   // web/js/*.js v pořadí jmen = složený skript stránky
const source = fs.readdirSync(jsDir).filter(f => f.endsWith('.js')).sort().map(f => fs.readFileSync(path.join(jsDir, f), 'utf8')).join('');
const element = () => ({children: [], appendChild(child) { this.children.push(child); },
  get childElementCount() { return this.children.length; }});
const posts = [], controls = [], alerts = [];
let promptText = '', promptAnswer = 'TEST ONLY approved';
const context = vm.createContext({document: {createElement: element},
  post: (...args) => { posts.push(args); return Promise.resolve(true); }, control: (...args) => controls.push(args),
  alert: text => alerts.push(text), latestPeers: [],
  prompt: text => { promptText = text; return promptAnswer; }, confirm: () => true});
vm.runInContext(source.slice(source.indexOf('const TASK_ERROR ='), source.indexOf('function attentionItems()')), context);
vm.runInContext(source.slice(source.indexOf('function renderTaskActions('), source.indexOf('function renderPause(')), context);
vm.runInContext(source.slice(source.indexOf('function ago('), source.indexOf('function clock(')), context);
vm.runInContext(source.slice(source.indexOf('function runProgress('), source.indexOf('function renderOpsTasks(')), context);
const base = {id: 2458, kind: 'task', recipient: 'codex', state: 'needs_review',
  last_error: 'fix: waiting for the human to approve this write-mode run',
  fix: {repo: '/TEST-ONLY/repo', base_commit: 'a'.repeat(40), allowed: ['src', 'tests']}};
const actions = changes => {
  const root = element();
  context.renderTaskActions({...base, ...changes}, root);
  return root.children[0].children;
};
const held = actions({});
assert(!held.some(b => b.textContent === '↻ Zkusit znovu'));
const approve = held.find(b => b.textContent === 'Povolit zápis jednou');
assert(approve);
approve.onclick();
assert(promptText.includes('/TEST-ONLY/repo') && promptText.includes('src, tests'));
assert.equal(posts[0][0], '/api/approve-fix');
assert.equal(posts[0][1].id, 2458);
assert.equal(posts[0][1].to, 'codex');
assert.equal(posts[0][1].reason, 'TEST ONLY approved');
assert.equal(controls.length, 0);
(async () => {
await Promise.resolve();
assert.match(alerts.at(-1), /Povoleno\. Úkol #2458/);
promptAnswer = '';
approve.onclick();
assert.equal(posts.length, 1, 'empty reason must not post');
assert.match(alerts.at(-1), /Bez důvodu povolit nejde/);
promptAnswer = 'TEST ONLY approved';
// TODO 5: průběžné hlášení mostu (syntetický stav, bez živé místnosti)
const run = {id: 2458, recipient: 'codex', state: 'started'};
context.latestPeers = [{agent: 'codex-bridge', seen_seconds_ago: 10, status: 'bridge: codex task #2458, running 600 s, last activity 5 s ago'}];
assert.equal(context.runProgress(run), 'Běží 10 min · naposledy aktivní právě teď · most se ozval právě teď');
assert.equal(context.runProgress({...run, id: 245}), '', 'another task id must not match');
assert.equal(context.runProgress({...run, state: 'pending'}), '');
context.latestPeers = [{agent: 'codex-bridge', seen_seconds_ago: 0, status: 'bridge: codex task #2458, running 30 s'}];
assert.equal(context.runProgress(run), 'Běží 30 s · most se ozval právě teď');
assert.match(vm.runInContext(`TASK_ERROR(${JSON.stringify(base.last_error)})`, context), /Povolit zápis jednou/);
for (const state of ['failed', 'needs_review', 'dead_letter']) {
  const retry = actions({state, last_error: 'TEST ONLY failure'}).find(b => b.textContent === '↻ Zkusit znovu');
  assert(retry, state);
  retry.onclick();
}
assert.equal(controls.length, 3);
assert(actions({last_error: 'fix: operator policy does not allow this repository or agent'})
  .some(b => b.textContent === '↻ Zkusit znovu'));
assert(actions({state: 'pending', last_error: ''}).some(b => b.textContent === 'Povolit zápis jednou'));
const taken = {state: 'pending', last_error: '', fix: null};
assert(!actions(taken).some(b => b.textContent === 'Uvolnit převzetí'));
actions({...taken, window_accepted_at: 12.5}).find(b => b.textContent === 'Uvolnit převzetí').onclick();
assert.equal(posts.at(-1)[0], '/api/retry');
assert.equal(posts.at(-1)[1].accepted_at, 12.5);
// Otevřený úkol starší než načtená historie musí zůstat v přehledu; novější stav z historie má přednost.
context.historyMessages = () => [{id: 7, kind: 'task', recipient: 'codex', state: 'succeeded'}];
vm.runInContext('var opsJobs = [{id: 3, state: "pending"}, {id: 7, state: "started"}];', context);
vm.runInContext(source.slice(source.indexOf('function openTasks('), source.indexOf('function renderOpsTasks(')), context);
assert.equal(context.openTasks(['pending', 'started']).map(m => m.id).join(), '3');
console.log('PASS: write approval has its own action; retry remains available for failures; run progress shown');
})().catch(err => { console.error(err); process.exit(1); });
