// A check of the page's own code that needs nothing installed: node tests/page_check.mjs
// It draws every view from a small state whose words try to break out of the page.
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import vm from 'node:vm';

const FILES = ['core', 'charts', 'overview', 'queue', 'history', 'usage', 'mac', 'settings', 'panel', 'setup', 'boat', 'prompts', 'choose'];
const folder = new URL('../pushboat/page/static/', import.meta.url);
const style = { fontSize: '16px', getPropertyValue: () => 'wide' };
const context = { setTimeout: (...a) => setTimeout(...a).unref(), clearTimeout, window: { innerWidth: 1440, innerHeight: 900 }, getComputedStyle: () => style, document: { addEventListener() {}, getElementById: () => ({}), querySelector: () => null, documentElement: { dataset: {} } }, location: { hash: '', reload() { context.reloaded = (context.reloaded || 0) + 1; } }, history: { replaceState() {} }, URLSearchParams, console };
vm.createContext(context);
const source = FILES.map((name) => readFileSync(new URL(name + '.js', folder), 'utf8')).join('\n');
vm.runInContext(source + '\nthis.PB = PB; this.h = h;', context);
const { PB, h } = context;

const NOW = Date.UTC(2026, 11, 21, 14, 40) / 1000;
const HOSTILE = '<img src=x onerror=alert(1)>"\' & ' + 'x'.repeat(200);
const ticket = (more) => ({ show: '#7', title: HOSTILE, goal: HOSTILE, release: HOSTILE, url: 'javascript:alert(1)', state: HOSTILE,
  lane: 1, start: NOW - 600, end: null, result: '', first: true, path: [{ k: 'w', a: NOW - 600, b: null, slot: 1, note: HOSTILE }],
  fixes: 0, lines: 0, tokens: 0, acts: [{ t: HOSTILE, do: { answer: 'stop', key: '7' }, main: false }], ...more });
const open = (more) => ({ key: '9', show: '#9', title: HOSTILE, release: HOSTILE, url: '', priority: 'High', stop: '', after: [], ...more });
const empty = () => ({ open: [], fresh: false, now: NOW, tz: 0, name: 'Pushboat', repo: HOSTILE, demo: false, situation: '', situations: [], paused: false, hold: null,
  headline: { case: '', lead: 'Nothing to do.', rest: '' }, ages: [], limit: 1, running: 0, checks: 1, checking: 0, questions: [], tickets: {},
  queue: { ready: [], waiting: [], parked: [] }, tokens: [],
  mac: { cores: 8, memory: 16, fan: true, each: [], load: 0, pressure: 'fine', now: null, rows: [] },
  disks: [{ name: 'Macintosh HD', free: 100, total: 500, parts: [1, 2, 397], floor: 15 }], releases: [], builds: [], backlog: [], soon: [],
  events: [], version: '0.2.0', build: 'abc1234', merged: { seen: 0, cleared: 0, new: 0 }, health: [], settings: { color: 'green', look: 'auto', text_size: 'small', awake: false, notify: true, lanes: 1, checks: 1, limit_minutes: 90, goal_minutes: 45,
    line_up: false, merge: 'ask', public: true, roles: {}, enough: { lanes: 1, checks: 1 } },
  roles: { agents: ['Claude Code'], models: { 'Claude Code': ['Opus', 'Sonnet'] } }, agents: [], rules: [], connections: [],
  newest: { version: '', at: 0, newer: false, hidden: false, command: 'brew upgrade x' } });
const busy = () => ({ ...empty(), open: [open(), open({ key: '10', show: '#10', stop: HOSTILE, after: [HOSTILE] })], limit: 8, running: 1, tickets: { 7: ticket(), 8: ticket({ show: '#8', end: NOW - 60, result: 'merged', lines: 4 }) },
  questions: [{ id: 'a', key: '7', head: HOSTILE, text: HOSTILE, buttons: [{ t: HOSTILE, do: { answer: 'pick', key: '7' }, main: true }], said: '', undo: null }],
  queue: { ready: [['7', NOW - 60]], waiting: [['8', HOSTILE]], parked: [] }, events: [[NOW - 60, '7', HOSTILE]], soon: [['Urgent', '7']],
  backlog: [{ name: HOSTILE, n: [1, 0, 2, 0] }], releases: [{ name: HOSTILE, tokens: 0, cells: [['7', 'w'], ['8', 'm']] }] });

const drawn = () => {
  const pages = PB.PAGES.map(([view]) => { PB.ui.view = view; return PB.str(PB.frame()); });
  for (const tab of PB.SECTIONS.map((s) => s[0])) { PB.ui.view = 'settings'; PB.ui.tab = tab; pages.push(PB.str(PB.frame())); }
  return pages;
};
let failed = 0;
const test = async (name, run) => {
  try { await run(); console.log('ok    ' + name); } catch (error) { failed += 1; console.log('FAIL  ' + name + '\n' + error.message); }
};

await test('what other people wrote is shown as text, never as markup', () => {
  PB.state = busy();
  PB.ui.sel = '7';
  PB.ui.open = true;
  const all = drawn().join('');
  assert.ok(all.includes('&lt;img src=x'));
  assert.ok(!all.includes('<img'));
  assert.ok(!all.includes('href="javascript:'));
  PB.state.fresh = true; PB.ui.view = 'overview'; PB.ui.open = false;
  assert.ok(!PB.str(PB.frame()).includes('<img'));
});

await test('nothing can scroll the page sideways to where the closed panel stands', () => {
  assert.match(readFileSync(new URL('style.css', folder), 'utf8'), /^\.p\.app \{[^}]*overflow: clip \}$/m);
});

await test('no two files give the same name to different things, because the later one would silently win', () => {
  const made = FILES.flatMap((name) => [...readFileSync(new URL(name + '.js', folder), 'utf8').matchAll(/^PB\.(\w+) = /gm)].map((m) => m[1]));
  assert.deepEqual(made.filter((name, i) => made.indexOf(name) !== i), []);
});

await test('a template escapes everything it is given and keeps what it built itself', () => {
  assert.equal(PB.str(h`<b title="${'"<'}">${[h`<i>${'&'}</i>`, false, null]}</b>`), '<b title="&quot;&lt;"><i>&amp;</i></b>');
});

await test('a first day with no history, release or build draws every view', () => {
  PB.state = empty();
  Object.assign(PB.ui, { sel: '', open: false, tips: {} });
  const all = drawn();
  for (const page of all) assert.ok(!/undefined|NaN|Infinity|\[object/.test(page), page.match(/.{60}(undefined|NaN|Infinity|\[object).{60}/)?.[0]);
  assert.ok(!all[0].includes('Release builds'));
  assert.ok(!all[0].includes('>Releases<'));
});

await test('Settings, General offers color, look and text size, each sending the one setting it changes', () => {
  PB.state = empty();
  Object.assign(PB.state.settings, { color: 'blue', look: 'dark', text_size: 'large' });
  Object.assign(PB.ui, { view: 'settings', tab: 'general' });
  const page = PB.str(PB.frame());
  const sent = [...page.matchAll(/data-do="([^"]*)"/g)].map((m) => JSON.parse(m[1].replaceAll('&quot;', '"'))).filter((d) => d.set);
  assert.deepEqual(sent, [{ set: { color: 'green' } }, { set: { color: 'blue' } }, { set: { look: 'auto' } }, { set: { look: 'light' } }, { set: { look: 'dark' } }]);
  for (const chosen of ['Blue', 'Dark']) assert.match(page, new RegExp(`aria-pressed="true"[^>]*>${chosen}<`));
  assert.match(page, /data-change="text_size" data-value="large"/);
});

await test('a pressed button says so to a screen reader', () => {
  PB.state = empty();
  PB.ui.view = 'overview';
  assert.match(PB.str(PB.rangeControl()), /aria-pressed="true"/);
});

await test('the last time under a chart is now, at its edge', () => {
  PB.state = busy(); PB.ui.view = 'overview'; PB.ui.r = 0;
  const axes = [...PB.str(PB.frame()).matchAll(/<div class="axis">(.*?)<\/div>/g)].map((m) => [...m[1].matchAll(/class="tk[^>]*>([^<]*)</g)].map((x) => x[1]));
  assert.ok(axes.length >= 4);
  axes.forEach((labels) => assert.equal(labels[labels.length - 1], PB.clock(NOW)));
});

await test('every time is written in the Mac’s own zone', () => {
  PB.state = { ...empty(), tz: -480 };
  assert.equal(PB.clock(NOW), '6:40 AM');
});

/* a program whose answers come when the test says so */
const slow = () => {
  const asked = [];
  PB.call = (method, path, body) => new Promise((yes, no) => asked.push({ path, body, yes, no }));
  Object.assign(PB, { render() {}, say(words) { PB.note = words; }, load() {}, go(view) { PB.ui.view = view; } });
  PB.busy.clear();
  Object.assign(PB, { state: empty(), setupData: { account: '', lanes: 2 }, down: '', note: '' });
  PB.ui.view = 'setup';
  return asked;
};
const settled = () => new Promise((done) => setTimeout(done));

await test('pointing at a mark opens its card', () => {
  slow(); PB.place = () => ({ x: 1, y: 2, t: '' });
  PB.pin({ dataset: { tip: 'tok|3' } });
  assert.deepEqual([PB.ui.tips.tok.key.join(), PB.ui.tips.tok.pin], ['3', true]);
  PB.ui.tips = {};
});

await test('a press is marked until its answer is on the page, and a second press on the same button is not sent', async () => {
  const asked = slow(), add = { setup: { check: true } }, sent = PB.send(add);
  PB.send(add);
  assert.deepEqual(asked.map((a) => a.path), ['/api/do']);
  assert.ok(PB.busy.has(JSON.stringify(add)));
  asked[0].yes(empty()); await settled();
  assert.ok(PB.busy.has(JSON.stringify(add)));
  asked[1].yes({ account: '', lanes: 2, added: true }); await sent;
  assert.equal(PB.busy.size, 0);
  assert.equal(PB.setupData.added, true);
});

await test('a choice shows before the program answers, and an answer from before it does not take it back', async () => {
  const asked = slow(), before = PB.refresh();
  PB.acts['setup-tracker'](true, { value: 'linear' });
  assert.equal(PB.setupData.tracker, 'linear');
  asked.find((a) => a.path === '/api/state').yes(empty()); asked.find((a) => a.path === '/api/setup').yes({ tracker: 'github', lanes: 2 });
  await before;
  assert.equal(PB.setupData.tracker, 'linear');
  const count = asked.length; await PB.refresh();
  assert.equal(asked.length, count);
});

await test('of two quick choices the last one stays', async () => {
  const asked = slow();
  PB.acts['setup-lanes']('1'); PB.acts['setup-lanes']('1');
  assert.equal(PB.setupData.lanes, 4);
  const [first, second] = asked;
  assert.deepEqual([first.body.setup.lanes, second.body.setup.lanes], [3, 4]);
  second.yes(empty()); await settled(); asked[2].yes({ lanes: 4 }); await settled();
  first.yes(empty()); await settled(); asked[3].yes({ lanes: 3 }); await settled();
  assert.equal(PB.setupData.lanes, 4);
  assert.deepEqual(asked.slice(4).map((a) => a.path).sort(), ['/api/setup', '/api/state']); /* and it looks once more */
});

await test('a choice that is refused goes back to what the program has', async () => {
  const asked = slow();
  PB.acts['setup-merge'](true, { value: 'protected' });
  assert.equal(PB.setupData.merge, 'protected');
  asked[0].no(new Error('Not on a public repository.')); await settled();
  asked[1].yes({ merge: 'ask' }); await settled();
  assert.deepEqual([PB.setupData.merge, PB.note, PB.busy.size], ['ask', 'Not on a public repository.', 0]);
});

await test('setup says what it is doing before its first answer', () => {
  slow(); PB.setupData = null;
  assert.match(PB.str(PB.setup()), /Looking at this Mac and GitHub\./);
  PB.down = 'Pushboat is not answering';
  assert.match(PB.str(PB.setup()), /Pushboat is not answering/);
});

const LIGHT = /Light stops mistakes\. It does not stop an agent that was misled.*Do not use Light in a Mac account that holds signing certificates/;
const sends = (page) => [...page.matchAll(/data-do="([^"]*)"/g)].map((m) => JSON.parse(m[1].replaceAll('&quot;', '"')));
const setupState = (more) => ({ login: 'larkspur', account: 'own', repo: 'larkspur/birdlist', repos: ['larkspur/birdlist'], shared: [], main: 'main', branches: ['main'], checks: [], lanes: 2,
  steps: ['in', 'project', 'agents', 'tests', 'issues', 'settings'].map((id) => ({ id, need: '' })), disk: { value: '', choices: [] }, merge: 'ask', public: false, started: false, tracker: 'github',
  linear: { key_url: '', saved: false, label: '', team: '', teams: [] }, ready: { text: '', warning: '' }, needs: [], ...more,
  test: { how: 'found', command: 'npm test', corrected: false, better: '', source: 'package.json', trial: null, ...(more || {}).test }, sandbox: { level: 'hidden', read: [], apple: false, watch: false, token: 'saved', ...(more || {}).sandbox } });
const step = (at, more) => { PB.setupData = setupState(more); Object.assign(PB.ui, { view: 'setup', step: at, shown: {}, how: 'found' }); return PB.str(PB.setup()); };
const trial = (more) => ({ command: 'npm test', state: 'failed', seconds: 3, text: HOSTILE, better: '', lower: '', ...more });

await test('the token of Claude is asked for with its command, a field and who keeps it', () => {
  const row = { step: 'in', k: 'warn', w: 'Needs you', head: 'Claude Code', text: 'It needs one.', fix: 'Copy the command', main: true, copy: 'claude setup-token', token: true };
  const page = step(0, { checks: [row] });
  assert.match(page, /data-act="copy-words" data-arg="claude setup-token"/);
  assert.match(page, /<input type="text" class="secret" id="claude-token"[^>]* autocomplete="off"[^>]* spellcheck="false"/); /* no password field: a browser would offer to keep the token */
  assert.match(page, /Pushboat keeps it in the Keychain of this Mac/);
  assert.match(page, /only for a paid plan/);
  assert.deepEqual(sends(page), []); /* and nobody is sent to the level with no protection */
  assert.doesNotMatch(step(0, { checks: [{ ...row, token: false, copy: '', fix: '' }] }), /claude-token/);
});

await test('a pasted token is sent once and stays in no field and in nothing the page keeps', async () => {
  const asked = slow(), field = { value: ' sk-ant-oat01-stand-in ' };
  context.document.getElementById = (id) => (id === 'claude-token' ? field : {});
  PB.setupData = setupState({ sandbox: { token: 'missing' } });
  const sent = PB.acts['claude-token']();
  assert.equal(JSON.stringify(asked[0].body), '{"setup":{"claude_token":"sk-ant-oat01-stand-in"}}');
  asked[0].yes(empty()); await settled(); asked[1].yes(setupState()); await sent;
  assert.ok(!JSON.stringify([field, PB.ui, PB.state, PB.setupData, PB.told, [...PB.busy]]).includes('stand-in'));
  await PB.acts['claude-token'](); /* an empty field sends nothing */
  assert.equal(asked.length, 2);
});

await test('a test that failed runs without the sandbox only after a yes', () => {
  const page = step(3, { test: { trial: trial({ ask: true }) } });
  assert.match(page, /It did not pass with Files hidden/);
  assert.match(page, /then runs with all your rights\./);
  assert.deepEqual(sends(page), [{ setup: { test: 'npm test' } }, { setup: { lower: true } }]);
  const after = step(3, { test: { trial: trial({ lower: 'none' }) } });
  assert.match(after, /It did not pass without the sandbox either/);
  assert.deepEqual(sends(after), [{ setup: { test: 'npm test' } }]);
});

await test('a test that passes only lower down says so, says what opens and offers that level', () => {
  const page = step(3, { test: { trial: trial({ lower: 'light' }) } });
  assert.match(page, /It did not pass with Files hidden/);
  assert.match(page, /It passes with Light/);
  assert.match(page, LIGHT);
  assert.ok(!page.includes('&lt;img src=x')); /* what it said is long, so it waits for a press */
  assert.deepEqual(sends(page), [{ setup: { test: 'npm test' } }, { setup: { sandbox: 'light' } }]);
  PB.acts.show('said');
  const shown = PB.str(PB.setup());
  assert.ok(shown.includes('&lt;img src=x') && !shown.includes('<img'));
  const other = step(3, { test: { trial: trial() } });
  assert.match(other, /It did not pass</);
  assert.deepEqual(sends(other), [{ setup: { test: 'npm test' } }]);
});

await test('a command that needs an option in the sandbox is offered with it, also the one that is saved already', () => {
  const better = 'swift test --disable-sandbox', use = /data-act="use-command" data-arg="swift test --disable-sandbox"/;
  assert.match(step(3, { test: { command: 'swift test', trial: trial({ command: 'swift test', state: 'options', better }) } }), use);
  assert.match(step(3, { test: { how: 'written', command: 'swift test', better } }), use);
  assert.match(step(3, { test: { command: better, corrected: true, source: 'Package.swift' } }), /macOS allows no sandbox inside another/);
});

await test('the agents own words are behind a press, and lanes that are free say what would fill them', () => {
  const card = { id: 'part-7', key: '7', head: 'Build the rest first?', text: 'One part is not built.', buttons: [], said: '', undo: null, details: [['Not built', [HOSTILE]]] };
  PB.state = { ...empty(), questions: [card], free: { text: '2 lanes are free.', button: { t: 'Choose issues', do: { go: 'queue' } } } };
  PB.ui.shown = {};
  assert.match(PB.str(PB.questions()), /Show details<\/button>/); assert.doesNotMatch(PB.str(PB.questions()), /class="qd"/);
  PB.ui.shown = { 'q-part-7': true };
  const open = PB.str(PB.questions());
  assert.match(open, /Hide details<\/button>/); assert.match(open, /class="qd"/); assert.ok(!open.includes('<img'));
  assert.match(PB.str(PB.freeLanes()), /2 lanes are free\..*Choose issues/);
  PB.state.free = null; assert.ok(!PB.freeLanes());
});

await test('an issue in Linear opens in Linear, and one on GitHub on GitHub', () => {
  const words = (url) => { PB.state = { ...empty(), tickets: { 7: ticket({ url }) } }; return PB.str(PB.ticketPanel('7')); };
  assert.match(words('https://linear.app/birds/issue/BIRD-7'), /Open in Linear</);
  assert.match(words('https://github.com/larkspur/birdlist/issues/7'), /Open on GitHub</);
});

await test('setup shows that the kit for Apple apps is on, where it does something', () => {
  assert.match(step(3, { sandbox: { apple: true } }), /Apple apps/);
  assert.doesNotMatch(step(3, { sandbox: { apple: true, level: 'light' } }) + step(3), /Apple apps/);
});

const uses = (sandbox, more) => { PB.setupData = setupState({ sandbox, ...more }); Object.assign(PB.ui, { view: 'settings', tab: 'agents', shown: {}, level: '', command: '' }); PB.state = empty(); return () => PB.str(PB.frame()); };

await test('Settings, Agents shows the three levels, the folders and the kit', () => {
  const page = uses({ read: ['~/tools'], apple: true })(), hostile = uses({ read: [HOSTILE] })();
  assert.match(page, /What agents can use/);
  assert.equal([...page.matchAll(/name="sandbox"/g)].length, 3);
  assert.match(page, /value="hidden" data-change="sandbox" checked/);
  assert.ok(hostile.includes('&lt;img src=x') && !hostile.includes('<img'));
  assert.deepEqual(sends(page).filter((d) => d.setup), [{ setup: { close: '~/tools' } }]);
  assert.match(page, /data-change="apple" checked/);
  assert.match(page, /names of some files outside their copy.*data-change="watch">/);
  PB.note = '';
  PB.note = '';
  assert.doesNotMatch(uses({ level: 'light' })(), /data-change="(apple|watch)"|id="folder"/); /* they do something only with files hidden */
});

await test('a lower level is taken only after it said what opens, and a higher one at once', async () => {
  const asked = slow(), draw = uses({ level: 'hidden' });
  PB.acts.sandbox(true, { value: 'light' });
  assert.equal(asked.length, 0);
  assert.match(draw(), LIGHT);
  assert.deepEqual(sends(draw()).filter((d) => d.setup), [{ setup: { sandbox: 'light' } }]);
  PB.acts.keep();
  assert.match(draw(), /value="hidden" data-change="sandbox" checked/);
  assert.deepEqual(sends(draw()).filter((d) => d.setup), []);
  uses({ level: 'light' });
  PB.acts.sandbox(true, { value: 'hidden' });
  assert.equal(JSON.stringify(asked[0].body), '{"setup":{"sandbox":"hidden"}}');
});

await test('who turns it on for the first time gives the token first, and then the level is taken', async () => {
  const asked = slow(), draw = uses({ level: 'off', token: 'missing' });
  context.document.getElementById = (id) => (id === 'claude-token' ? { value: 'sk-ant-oat01-stand-in' } : {});
  PB.acts.sandbox(true, { value: 'hidden' });
  assert.equal(asked.length, 0);
  assert.match(draw(), /id="claude-token"/);
  const sent = PB.acts['claude-token']();
  asked[0].yes(empty()); await settled(); asked[1].yes(setupState({ sandbox: { level: 'off' } })); await settled();
  assert.equal(JSON.stringify(asked[2].body), '{"setup":{"sandbox":"hidden"}}');
  asked[2].yes(empty()); await settled(); asked[3].yes(setupState()); await sent;
  assert.doesNotMatch(draw(), /id="claude-token"/);
});

/* a small stand-in for the page: just the elements that an answer is written into */
const part = (more) => ({ dataset: {}, classList: { all: [], add(name) { this.all.push(name); } }, innerHTML: '', getAttribute: () => null, setAttribute(name, value) { this[name] = value; }, matches: () => false, closest: () => null, querySelectorAll: () => [], compareDocumentPosition: () => 4, ...more });
const pressed = (dataset, run) => { const el = part({ dataset }); PB.pressing(el, run); return el; };

await test('a button that was taken shows a check and one word in place of its label', async () => {
  const asked = slow(), add = { setup: { folder: '~/tools' } };
  pressed({ do: JSON.stringify(add) }, () => PB.send(add));
  asked[0].yes(empty()); await settled(); asked[1].yes(setupState()); await settled();
  assert.deepEqual([PB.told.ok, PB.told.words], [true, 'Added']);
  const button = part({ dataset: { do: JSON.stringify(add) }, matches: (what) => what === '.btn' });
  PB.writeAnswer(part({ querySelectorAll: () => [button] }));
  assert.match(button.innerHTML, /<svg class="ic ck-in"[^]*<\/svg>Added<\/span>/);
  PB.textWidth = () => 40;
  for (const [room, words] of [[59, ''], [96, 'Added']]) { /* the button keeps its width, so a word that has no room is left out */
    const narrow = part({ dataset: button.dataset, matches: button.matches });
    PB.told.room = room;
    PB.writeAnswer(part({ querySelectorAll: () => [narrow] }));
    assert.deepEqual([narrow.style, narrow.innerHTML.endsWith(`</svg>${words}</span>`)], [`width: ${room}px`, true]);
  }
  PB.hush();
  assert.equal(PB.told, null);
});

await test('a key of Linear that is saved can be replaced, and its field closes when the new one is taken', async () => {
  const ask = () => PB.str(PB.asks.issues(setupState({ tracker: 'linear', linear: { saved: true, teams: [], label: '', team: '', key_url: '' } }), 'Issues'));
  PB.ui.shown = {};
  assert.match(ask(), /data-act="show" data-arg="linear-key"/); assert.doesNotMatch(ask(), /id="linear-key"/);
  PB.ui.shown = { 'linear-key': true };
  assert.match(ask(), /id="linear-key"/);
  const asked = slow();
  context.document.getElementById = (id) => (id === 'linear-key' ? { value: 'lin_api_new' } : {});
  PB.setupData = setupState({ tracker: 'linear' });
  const sent = PB.acts['setup-key']();
  assert.equal(JSON.stringify(asked[0].body), '{"setup":{"linear_key":"lin_api_new"}}');
  asked[0].yes(empty()); await settled(); if (asked[1]) asked[1].yes(setupState({ tracker: 'linear' })); await sent;
  assert.equal(PB.ui.shown['linear-key'], false);
});

await test('a refused press says why in the line of its own field, in no other place, and the field keeps what was typed', async () => {
  const asked = slow(), field = { value: 'lin_api_wrong' };
  context.document.getElementById = (id) => (id === 'linear-key' ? field : {});
  pressed({ act: 'setup-key' }, () => PB.acts['setup-key']());
  asked[0].no(new Error('Linear does not know that key <b>')); await settled(); asked[1].yes(setupState({ tracker: 'linear' })); await settled();
  assert.deepEqual([PB.told.ok, field.value, PB.note], [false, 'lin_api_wrong', '']);
  const hint = part(), input = part(), box = { querySelector: () => input, querySelectorAll: () => [hint] };
  hint.closest = () => box;
  const button = part({ dataset: { act: 'setup-key' }, closest: () => box, parentNode: box });
  PB.writeAnswer(part({ querySelectorAll: () => [button] }));
  assert.match(hint.innerHTML, /Linear does not know that key &lt;b&gt;\.<\/span>/);
  assert.deepEqual([hint.classList.all.join(), input['aria-invalid'], button.innerHTML], ['bad', 'true', '']);
  PB.ui.view = 'overview'; PB.writeAnswer(part()); /* another page, so the words are gone */
  assert.equal(PB.told, null);
});

await test('Refresh says that a look still goes on, and never that it read when it did not', async () => {
  for (const [late, ok, words] of [[0, true, 'Read again'], [NOW - 60, false, `Pushboat is still reading, since ${PB.clock(NOW - 60)}. This page changes when it is done.`]]) {
    const asked = slow();
    PB.ui.view = 'overview'; pressed({ do: '{"refresh":true}' }, () => { PB.pressed && PB.send({ refresh: true }); });
    asked[0].yes({ ...empty(), late }); await settled();
    assert.deepEqual([PB.told.ok, PB.told.words, !!PB.told.calm], [ok, words, !ok]);
    PB.hush();
  }
});

await test('what the page sends by itself answers nowhere', async () => {
  const asked = slow();
  pressed({ act: 'bell' }, () => PB.send({ seen: 'merged' }, undefined, null));
  asked[0].yes(empty()); await settled();
  assert.equal(PB.told, null);
});

await test('every action has a word of its own size', () => {
  for (const words of [...Object.values(PB.DONE.setup), ...Object.values(PB.DONE).filter((w) => typeof w === 'string')]) assert.ok(words.length <= 10, words);
  assert.deepEqual([PB.wordFor({ set: { lanes: 2 } }), PB.wordFor({ setup: { linear_key: 'k' } }), PB.wordFor({ setup: { branch: 'main' } }), PB.wordFor({ key: '7', answer: 'park' })], ['Saved', 'Connected', 'Saved', 'Done']);
});

await test('a card on Overview opens the part of Settings that it names', () => {
  slow(); PB.ui.tab = 'general';
  PB.onClick({ target: { closest: (what) => (what.includes('data-do') ? { dataset: { do: '{"go":"settings","tab":"agents"}' } } : null) } });
  assert.deepEqual([PB.ui.view, PB.ui.tab], ['settings', 'agents']);
});

await test('what is chosen is started with one press, and what an agent cannot do yet cannot be chosen', () => {
  PB.state = { ...empty(), fresh: true, limit: 1, open: [open({ title: 'One' }), open({ key: '10', title: 'Two' }), open({ key: '11', title: 'Three', stop: 'Has no goal' })] };
  Object.assign(PB.ui, { view: 'overview', picked: { 9: true, 10: true, 11: true }, release: '', look: '', sure: '' });
  const page = PB.str(PB.frame());
  assert.deepEqual(sends(page).filter((d) => d.ready), [{ ready: ['9', '10'] }]);
  assert.match(page, /Start 2 issues/);
  assert.match(page, /1 waits in the queue until a lane is free/);
  assert.match(page, /value="11"[^>]*disabled/);
  PB.state.open = [];
  assert.match(PB.str(PB.frame()), /There are no open issues in/);
  PB.ui.picked = {};
});

await test('throwing work away is sent only by the second press', () => {
  PB.state = { ...empty(), tickets: { 7: ticket({ acts: [{ t: 'Throw away', do: { throw: '7' }, main: false }] }) }, queue: { ready: [], waiting: [], parked: [['7', 'Stopped by you']] } };
  Object.assign(PB.ui, { view: 'queue', sure: '' });
  assert.deepEqual(sends(PB.str(PB.frame())).filter((d) => d.throw), []);
  PB.ui.sure = '7';
  assert.deepEqual(sends(PB.str(PB.frame())).filter((d) => d.throw), [{ throw: '7' }]);
});

await test('another project is taken only after a second press, once Pushboat works on one', () => {
  const asked = slow(), draw = (started) => step(1, { started, repos: ['larkspur/birdlist', 'larkspur/website'] });
  PB.ui.repo = ''; draw(true);
  PB.acts['setup-repo']('larkspur/website');
  assert.equal(asked.length, 0);
  assert.match(PB.str(PB.setup()), /Do you want to change to larkspur\/website\?.*removes its working copies of larkspur\/birdlist/s);
  PB.acts['repo-keep']();
  assert.doesNotMatch(PB.str(PB.setup()), /Do you want to change to/);
  PB.acts.practice();
  assert.match(PB.str(PB.setup()), /Do you want to change to the practice project\?/);
  PB.acts['repo-move']();
  assert.equal(JSON.stringify(asked[0].body), '{"setup":{"practice":true}}');
  draw(false); /* the first choice, in setup, is taken at once */
  PB.acts['setup-repo']('larkspur/website');
  assert.equal(JSON.stringify(asked[1].body), '{"setup":{"repo":"larkspur/website"}}');
});

await test('"Do not ask me" is taken only after a second press, in Settings and in setup', async () => {
  const asked = slow();
  PB.state = empty(); PB.state.settings = { ...PB.state.settings, public: false };
  Object.assign(PB.ui, { view: 'settings', tab: 'work', merge: '' });
  const draw = () => PB.str(PB.frame());
  PB.acts.merge(true, { value: 'auto' });
  assert.equal(asked.length, 0);
  assert.match(draw(), /no person reads them first\./);
  assert.match(draw(), /value="auto" data-change="merge" checked/);
  PB.acts['merge-keep']();
  assert.match(draw(), /value="ask" data-change="merge" checked/);
  assert.doesNotMatch(draw(), /no person reads them first/);
  PB.acts.merge(true, { value: 'auto' });
  PB.acts.merge('yes', {});
  assert.equal(JSON.stringify(asked[0].body), '{"set":{"merge":"auto"}}');
  PB.acts.merge(true, { value: 'protected' });
  assert.equal(JSON.stringify(asked[1].body), '{"set":{"merge":"protected"}}');
  assert.doesNotMatch(step(5), /no person reads them first/);
  PB.acts['setup-merge'](true, { value: 'auto' });
  assert.equal(asked.length, 2);
  assert.match(PB.str(PB.setup()), /no person reads them first/);
});

await test('Settings says what a working copy keeps on a private project, and what goes with an agent whose files are hidden', () => {
  const work = (more) => { PB.state = empty(); PB.state.settings = { ...PB.state.settings, ...more }; Object.assign(PB.ui, { view: 'settings', tab: 'work' }); return PB.str(PB.frame()); };
  assert.match(work({ public: false }), /It also keeps whatever the last issue left there\./);
  assert.doesNotMatch(work({ public: true }), /whatever the last issue left/);
  assert.match(PB.LEVELS.hidden[1], /Claude’s own sign-in goes with the agent, and agents can use the internet\./);
});

await test('the bell counts what merged since it was opened, lists it with a link to each issue, and is then at nothing', async () => {
  const asked = slow(), merged = (n, ago) => ticket({ show: '#' + n, title: 'Issue ' + n, state: 'Merged', end: NOW - ago, result: 'merged' });
  PB.state = { ...empty(), tickets: { 7: merged(7, 60), 8: merged(8, 7200), 9: ticket({ end: NOW - 30, result: 'stopped' }) }, merged: { seen: NOW - 3600, cleared: 0, new: 1 } };
  Object.assign(PB, { history: { 30: { days: [], tickets: [{ key: '5', ...merged(5, 5 * 86400) }, { key: '7', ...merged(7, 60) }, { key: '3', ...merged(3, 40 * 86400) }] } } });
  Object.assign(PB.ui, { view: 'overview', open: false, sel: '', back: false, since: null, all: false });
  const draw = () => PB.str(PB.frame());
  assert.match(draw(), /aria-label="Merged, 1 new".*<span class="bn">1<\/span>/s);
  PB.acts.bell();
  assert.equal(JSON.stringify(asked[0].body), '{"seen":"merged"}');
  asked[0].yes({ ...PB.state, merged: { seen: NOW, cleared: 0, new: 0 } }); await settled();
  const list = draw();
  assert.match(list, /aria-label="Merged, nothing new".*<span class="bn"><\/span>/s);
  assert.match(list, /1 new since you last looked\./);
  assert.deepEqual([...list.matchAll(/class="dot( new)?"/g)].map((m) => !!m[1]), [true, false, false]); /* marked while it is open */
  assert.deepEqual([...list.matchAll(/ln mg" data-key="(\d+)"/g)].map((m) => m[1]), ['7', '8', '5']); /* newest first, each once, 30 days at most */
  assert.deepEqual([...list.matchAll(/<h3 data-key="d-([^"]*)"/g)].map((m) => m[1]), ['Today', 'Wednesday, Dec 16']);
  PB.acts.see('7');
  assert.match(draw(), /Back to Merged/);
  PB.acts.bell();
  assert.match(draw(), /1 new since you last looked\./);
  assert.deepEqual(sends(draw()).filter((d) => d.clear), [{ clear: 'merged' }]);
  PB.state = { ...PB.state, merged: { seen: NOW - 100, cleared: NOW - 100, new: 0 } }; /* cleared before issue 7 merged */
  assert.deepEqual([...draw().matchAll(/ln mg" data-key="(\d+)"/g)].map((m) => m[1]), ['7']);
  PB.state = { ...PB.state, merged: { seen: NOW, cleared: NOW, new: 0 } };
  assert.match(draw(), /There is nothing in this list\. History has every merge\./);
  assert.deepEqual(sends(draw()).filter((d) => d.clear), []);
  PB.acts.shut();
  PB.acts.see('7');
  assert.doesNotMatch(draw(), /Back to Merged/);
  PB.acts.shut();
  PB.history = {};
});

await test('the version that runs is on every page and in Settings, and a page of another version loads itself again', async () => {
  PB.state = empty(); Object.assign(PB.ui, { view: 'overview', open: false, sel: '' });
  assert.match(PB.str(PB.frame()), /<span>Version<\/span> <span>0\.2\.0 \(abc1234\)<\/span>/);
  Object.assign(PB.ui, { view: 'settings', tab: 'general' });
  assert.match(PB.str(PB.frame()), /<b>0\.2\.0 \(abc1234\)<\/b>/);
  const asked = slow();
  PB.ui.view = 'overview';
  for (const [build, times] of [['abc1234', 0], ['def5678', 1]]) {
    const done = PB.refresh();
    asked.pop().yes({ ...empty(), build }); await done;
    assert.equal(context.reloaded || 0, times);
  }
  assert.equal(PB.state.build, 'abc1234');
});

await test('Tokens on Overview is the project, and the other chats stand below it', () => {
  const says = (row) => { PB.state = { ...empty(), tokens: [[NOW - 600, ...row]] }; PB.ui.r = 3; const s = PB.str(PB.figures()); return s.slice(s.indexOf('>Tokens<')); };
  assert.match(says([60e6, 20e6, 20e6, 900e6]), /aria-label="100M".*other chats: 900M/s);
  assert.match(says([60e6, 20e6, 20e6, 0]), /aria-label="100M".*20% of it is chats/s);
  assert.match(says([0, 0, 0, 900e6]), /aria-label="0M".*other chats: 900M/s);
});

await test('a newer version is a card with its command, and Settings says what the last look found', () => {
  const newest = { version: '0.3.1', at: NOW - 120, newer: true, hidden: false, command: 'brew upgrade a/tap/b' };
  PB.state = { ...empty(), newest, questions: [{ id: 'newer', key: '', head: 'Pushboat 0.3.1 is ready to install.', text: 'Run it:', command: newest.command, buttons: [{ t: 'Not now', do: { later: '0.3.1' }, main: false }], said: '', undo: null, details: [] }] };
  Object.assign(PB.ui, { view: 'overview', open: false, sel: '' });
  const card = PB.str(PB.questions());
  assert.match(card, /<code>brew upgrade a\/tap\/b<\/code>/);
  assert.match(card, /data-act="copy-words" data-arg="brew upgrade a\/tap\/b">Copy the command</);
  assert.match(card, /href="https:\/\/pushboat\.dev\/changelog\.html"/);
  assert.deepEqual(sends(card), [{ later: '0.3.1' }]);
  const says = (more) => { PB.state = { ...empty(), newest: { ...newest, ...more } }; Object.assign(PB.ui, { view: 'settings', tab: 'general' }); return PB.str(PB.frame()); };
  assert.match(says({}), /Pushboat 0\.3\.1 is ready to install\..*<code>brew upgrade a\/tap\/b<\/code>/s);
  assert.match(says({ newer: false }), /This is the newest version\. Pushboat looked 2 min ago\./);
  assert.match(says({ newer: false, version: '', at: 0 }), /does not know the newest version yet/);
  assert.ok(sends(says({})).some((d) => d.newest === 'look'));
  assert.match(says({}), /data-change="updates"/);
});

await test('every button that opens a part of Settings opens one that is there', () => {
  PB.state = empty(); PB.setupData = setupState();
  Object.assign(PB, { go(view) { PB.ui.view = view; } });
  PB.acts.rules();
  assert.match(PB.str(PB.frame()), /This project’s rules/);
});

await test('the bell counts to 99 and then says so', () => {
  PB.state = { ...empty(), merged: { seen: 0, new: 140 } };
  assert.match(PB.str(PB.bell()), /aria-label="Merged, 140 new".*>99\+</s);
});

await test('Overview says in one line which protection is off, and nothing when none is', () => {
  const says = (more) => { PB.state = empty(); PB.state.settings = { ...PB.state.settings, sandbox: 'hidden', ...more }; PB.ui.view = 'overview'; return PB.str(PB.frame()); };
  assert.doesNotMatch(says({}), /class="stand"/);
  assert.doesNotMatch(says({ merge: 'protected' }), /class="stand"/);
  assert.match(says({ merge: 'auto' }), /“Do not ask me” is on\./);
  assert.match(says({ sandbox: 'light' }), /“Light” is on\. Agents can read and change your files\./);
  assert.match(says({ sandbox: 'off' }), /They can use this Mac as you can\./);
  const both = says({ merge: 'auto', sandbox: 'off' });
  assert.equal(both.match(/class="stand"/g).length, 1);
  assert.deepEqual(sends(both).filter((d) => d.go === 'settings').map((d) => d.tab), ['work', 'agents']);
});

await test('a test on GitHub has a row of its own and is never drawn over the work of another issue', () => {
  const step = (k, from, to, slot) => ({ k, a: NOW - from, b: to === null ? null : NOW - to, slot, note: '' });
  Object.assign(PB.ui, { view: 'overview', open: false, sel: '', r: 3 });
  PB.state = { ...empty(), limit: 1, running: 1, merging: 2, tickets: {
    7: ticket({ lane: 0, start: NOW - 3000, path: [step('w', 3000, 2000, 1), step('r', 2000, 1500, 1), step('c', 1500, null, 0)] }),
    8: ticket({ show: '#8', lane: 1, start: NOW - 1400, path: [step('w', 1400, null, 1)] }),
    9: ticket({ show: '#9', lane: 0, start: NOW - 1000, path: [step('c', 1000, null, 0)] }) } };
  const rows = Object.fromEntries(PB.str(PB.lanes()).split('<div class="lane"').slice(1).map((row) => [row.match(/data-key="([^"]*)"/)[1], row]));
  const bars = (name) => [...rows[name].matchAll(/aria-label="(#\d+), (\w+),/g)].map((m) => m[1] + ' ' + m[2]);
  assert.deepEqual(bars('Lane 1'), ['#7 Writing', '#7 Review', '#8 Writing']);
  assert.deepEqual(bars('GitHub'), ['#7 Test', '#9 Test']);
  assert.match(rows['Lane 1'], /Lane 1, Writing #8/);
  assert.match(rows['GitHub'], /Testing #7, #9/);
  assert.deepEqual([...rows['GitHub'].matchAll(/top: calc\(([\d.]+)% \+ \dpx\); bottom: ([\d.]+)%/g)].map((m) => [+m[1], +m[2]]), [[0, 50], [50, 0]]); /* both can be seen */
  /* tested in no time before its review ended, then waited, and merged: one bar, and the lane names who had it */
  PB.state.tickets = { 8: PB.state.tickets[8],
    7: ticket({ start: NOW - 3000, end: NOW - 300, result: 'merged', path: [step('w', 3000, 2000, 1), step('r', 2000, 1500, 1), step('c', 1450, 1450, 0)] }) };
  const later = PB.str(PB.lanes());
  assert.equal(later.match(/aria-label="#7, Test,/g).length, 1);
  assert.equal(PB.inLane(1, NOW - 1000, false)[0], '8');
  assert.equal(PB.inLane(1, NOW - 1700, false)[0], '7');
  /* without reviews, the change keeps its lane while GitHub tests it */
  PB.state.tickets = { 7: ticket({ lane: 1, start: NOW - 3000, path: [step('w', 3000, 2000, 1), step('c', 1500, null, 0)] }) };
  assert.match(PB.str(PB.lanes()), /Lane 1, Test #7/);
  PB.state.tickets = { 8: ticket({ show: '#8', lane: 1, start: NOW - 1400, path: [step('w', 1400, null, 1)] }) };
  assert.doesNotMatch(PB.str(PB.lanes()), /data-key="GitHub"/); /* a project that tests on this Mac */
});

await test('a test of the merge line on this Mac has a row of its own, one time for each change in it', () => {
  const step = (k, from, to, slot, note = '') => ({ k, a: NOW - from, b: to === null ? null : NOW - to, slot, note });
  Object.assign(PB.ui, { view: 'overview', open: false, sel: '', r: 3 });
  const together = (key, other) => ticket({ show: '#' + key, lane: 0, start: NOW - 3000, path: [step('w', 3000, 2000, 1), step('c', 2000, 1900, 1), step('r', 1900, 1500, 1), step('c', 900, null, 1, `In the merge line, with #${other}`)] });
  PB.state = { ...empty(), limit: 1, running: 1, merging: 2, tickets: { 7: together(7, 9), 8: ticket({ show: '#8', lane: 1, start: NOW - 1400, path: [step('w', 1400, null, 1)] }), 9: together(9, 7) } };
  const rows = Object.fromEntries(PB.str(PB.lanes()).split('<div class="lane"').slice(1).map((row) => [row.match(/data-key="([^"]*)"/)[1], row]));
  assert.match(rows['Merge line'], /Merge line, Testing #7, #9/);
  assert.match(rows['Lane 1'], /Lane 1, Writing #8/);
  assert.equal(rows['Lane 1'].match(/aria-label="#\d+, Test,/g).length, 2); /* the first test of each, in the lane that it had */
  assert.equal(rows['GitHub'], undefined);
});

await test('Stop all is sent only by the second press, and cannot be pressed while nothing runs', () => {
  const draw = (running) => { PB.state = { ...empty(), running, merging: 0 }; return PB.str(PB.frame()); };
  for (const view of ['overview', 'queue']) {
    Object.assign(PB.ui, { view, stopping: false });
    assert.match(draw(0), /data-act="stop-ask" aria-expanded="false" disabled/);
    assert.deepEqual(sends(draw(1)).filter((d) => d.stop_all), []);
    PB.acts['stop-ask']();
    assert.deepEqual(sends(draw(1)).filter((d) => d.stop_all), [{ stop_all: true }]);
    assert.deepEqual(sends(draw(0)).filter((d) => d.stop_all), []);
  }
  PB.ui.stopping = false;
});

await test('History and Usage do not say that there is nothing before they know', () => {
  PB.state = empty(); Object.assign(PB, { history: {}, usage: {}, lastUsage: null, down: '' }); Object.assign(PB.ui, { view: 'history', r: 168 });
  assert.match(PB.str(PB.frame()), /Reading the numbers/);
  assert.doesNotMatch(PB.str(PB.frame()), /No issue matches|0 merged/);
  PB.ui.view = 'usage';
  assert.match(PB.str(PB.frame()), /Reading the numbers/);
  PB.ui.r = 0;
});

await test('Usage has no card for a Claude limit, also when a run named the 5-hour one', () => {
  const three = (one) => [one, one, one];
  const read = { hours: 12, total: 5e6, others: 0, bins: [], models: [], tries: three({ tokens: 1, runs: 1 }), long: three({ tokens: 1, runs: 1, typical: 1 }), chats: [], chatTokens: 0, chatNote: '', big: [], sizes: [],
    limits: [{ name: '5-hour limit', from: 0, resets: 18000, used: 43, points: [[0, 0], [9000, 43]], reached: null }] };
  PB.state = empty(); Object.assign(PB, { usage: { [PB.hours()]: read }, lastUsage: null }); PB.ui.view = 'usage';
  const page = PB.str(PB.frame());
  assert.match(page, /Biggest issues/);
  assert.doesNotMatch(page, /allowance|5-hour limit/);
  PB.usage = {};
});

process.exit(failed ? 1 : 0);
