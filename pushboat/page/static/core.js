/* The page's one name, its HTML template, painting, calls, times, numbers, the frame and the events. */
const PB = {
  state: null, history: {}, usage: {}, setupData: null, down: '', note: '', views: {}, cards: {}, acts: {}, busy: new Map(), pressed: null, told: null, turn: 0,
  ui: { view: 'overview', r: 0, sel: '', open: false, tips: {}, hov: null, iso: '', by: '', tab: 'general',
    ht: 'tickets', res: 'all', find: '', saved: false, ask: '', answers: null, sent: false, copied: false, tint: '',
    step: undefined, shown: {}, how: '', command: '', level: '', picked: {}, release: '', look: '', more: false, sure: '', stopping: false, merge: '', repo: '', back: false, since: null, all: false },
};

/* ---------- HTML from a template: everything is escaped unless h built it ---------- */
PB.raw = (s) => ({ html: String(s) });
PB.esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
PB.str = (v) => {
  if (v === null || v === undefined || v === false || v === true) return '';
  if (Array.isArray(v)) return v.map(PB.str).join('');
  return v.html !== undefined ? v.html : PB.esc(v);
};
const h = (parts, ...values) => PB.raw(parts.reduce((out, part, i) => out + part + (i < values.length ? PB.str(values[i]) : ''), ''));

/* ---------- painting: change only what differs, so elements keep their transitions, focus and text ---------- */
PB.paint = (root, html) => {
  const next = document.createElement('template');
  next.innerHTML = PB.str(html);
  if (root.id === 'app') PB.writeAnswer(next.content);
  const had = document.activeElement;
  PB.morph(root, next.content);
  if (had && had !== document.body && document.activeElement !== had && had.isConnected) had.focus({ preventScroll: true });
};
/* what PB.settle measured stays on the element from one painting to the next, so the highlight has a place to slide from */
PB.measured = (n, name) => name === 'data-thin' || name === 'aria-busy' || (name === 'style' && n.className === 'on');
PB.keyOf = (n) => (n.nodeType === 1 ? n.getAttribute('data-key') : null);
PB.same = (a, b) => a.nodeType === b.nodeType && a.nodeName === b.nodeName && PB.keyOf(a) === PB.keyOf(b);
PB.morph = (from, to) => {
  const keyed = new Map();
  for (const n of from.childNodes) if (PB.keyOf(n) !== null) keyed.set(PB.keyOf(n), n);
  let at = from.firstChild;
  for (const want of Array.from(to.childNodes)) {
    const key = PB.keyOf(want);
    let have = null;
    if (key !== null) have = keyed.get(key) || null;
    else {
      for (let n = at; n; n = n.nextSibling) if (PB.keyOf(n) === null && PB.same(n, want)) { have = n; break; }
    }
    if (have && PB.same(have, want)) {
      keyed.delete(key);
      if (have === at) at = at.nextSibling;
      else from.insertBefore(have, at);
      PB.patch(have, want);
    } else from.insertBefore(want, at);
  }
  while (at) { const gone = at; at = at.nextSibling; gone.remove(); }
};
PB.patch = (have, want) => {
  if (have.nodeType !== 1) { if (have.nodeValue !== want.nodeValue) have.nodeValue = want.nodeValue; return; }
  const typedValue = have.getAttribute('value');
  for (const a of Array.from(have.attributes)) if (!want.hasAttribute(a.name) && !PB.measured(have, a.name)) have.removeAttribute(a.name);
  for (const a of Array.from(want.attributes)) if (have.getAttribute(a.name) !== a.value) have.setAttribute(a.name, a.value);
  if (have.nodeName === 'INPUT') {
    if (have.type === 'checkbox' || have.type === 'radio') have.checked = want.hasAttribute('checked');
    else if (want.getAttribute('value') !== typedValue && document.activeElement !== have) have.value = want.getAttribute('value') || '';
  }
  PB.morph(have, want);
};
/* a select takes its value once its options are there */
/* after a painting: the highlight goes under the chosen part of each control, and a time label hides that would crowd its
newer neighbor or the minute being read */
PB.settle = () => {
  const app = document.getElementById('app'), rem = PB.rem(), size = (px) => (px / rem).toFixed(3) + 'rem';
  const chosen = [...app.querySelectorAll('.seg > [aria-pressed=true]')].map((b) => [b.parentNode.querySelector('.on'), `left: ${size(b.offsetLeft)}; width: ${size(b.offsetWidth)}`]);
  const range = document.createRange(), thin = [];
  app.querySelectorAll('.axis, .tok').forEach((row) => {
    const labels = [...row.querySelectorAll('.tk, .tl')].filter((l) => l.textContent), read = row.querySelector('.tt[style*="opacity: 1"]');
    const minute = read && read.getBoundingClientRect(), gap = 0.45 * rem;
    let next = Infinity;
    labels.map((l) => { range.selectNodeContents(l); return [l, range.getBoundingClientRect(), l.matches('.nw')]; }).sort((a, b) => b[2] - a[2] || b[1].left - a[1].left).forEach(([l, at]) => {
      const fits = at.right + gap <= next && !(minute && at.right + gap > minute.left && at.left - gap < minute.right);
      thin.push([l, !fits]);
      if (fits) next = at.left;
    });
  });
  chosen.forEach(([on, style]) => { if (on && on.getAttribute('style') !== style) on.setAttribute('style', style); });
  thin.forEach(([l, hide]) => l.toggleAttribute('data-thin', hide));
  const waits = new Set(PB.busy.values());
  app.querySelectorAll(PB.CONTROLS).forEach((b) => { if (waits.has(b) || PB.busy.has(b.dataset.do)) b.setAttribute('aria-busy', 'true'); else b.removeAttribute('aria-busy'); });
  const main = app.querySelector('.panel');
  if (main !== PB.watched && window.ResizeObserver) { /* the sidebar opening and closing makes it wider and narrower */
    PB.eye = PB.eye || new ResizeObserver(() => PB.settle());
    PB.eye.disconnect();
    PB.watched = main;
    if (main) PB.eye.observe(main);
  }
};
PB.selects = (root) => root.querySelectorAll('select[data-value]').forEach((s) => { if (s.value !== s.dataset.value) s.value = s.dataset.value; });

/* ---------- calls ---------- */
PB.call = async (method, path, body) => {
  const init = { method, headers: { 'X-Pushboat': '1' }, cache: 'no-store' };
  if (body !== undefined) { init.headers['Content-Type'] = 'application/json'; init.body = JSON.stringify(body); }
  let res;
  try { res = await fetch(path, init); } catch (e) { throw Object.assign(new Error('Pushboat is not answering'), { down: true }); }
  const text = await res.text();
  const json = (res.headers.get('Content-Type') || '').includes('json');
  let data = text;
  if (json) { try { data = JSON.parse(text); } catch (e) { data = text; } }
  if (!res.ok) throw new Error((data && data.error) || (!json && text.slice(0, 200)) || 'That did not work');
  return data;
};

/* the spreadsheet comes with its own file name, so a plain link saves it */
PB.download = () => Object.assign(document.createElement('a'), { href: '/api/history.csv', download: 'history.csv' }).click();

/* ---------- times and numbers ---------- */
PB.local = (t) => new Date((t + (PB.state ? PB.state.tz : 0) * 60) * 1000);
PB.clock = (t) => { const d = PB.local(t), hr = d.getUTCHours(); return ((hr + 11) % 12 + 1) + ':' + String(d.getUTCMinutes()).padStart(2, '0') + (hr < 12 ? ' AM' : ' PM'); };
PB.MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec'];
PB.DAYS = ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'];
PB.date = (t) => { const d = PB.local(t); return PB.MONTHS[d.getUTCMonth()] + ' ' + d.getUTCDate(); };
PB.dayNumber = (t) => Math.floor((t + PB.state.tz * 60) / 86400);
PB.since = (t) => { const ago = PB.dayNumber(PB.state.now) - PB.dayNumber(t); return ago < 1 ? PB.clock(t) : ago === 1 ? 'yesterday' : PB.date(t); };
PB.span = (seconds) => { const m = Math.max(1, Math.round(seconds / 60)); return m < 60 ? m + ' min' : Math.floor(m / 60) + ' h ' + (m % 60) + ' min'; };
PB.ago = (s) => (s < 60 ? Math.max(0, Math.round(s)) + ' s ago' : s < 3600 ? Math.round(s / 60) + ' min ago' : s < 86400 ? Math.round(s / 3600) + ' h ago' : Math.round(s / 86400) + ' d ago');
PB.M = (n) => {
  const x = n / 1e6;
  if (!n) return '0M';
  if (x >= 1000) return (x / 1000).toFixed(1) + 'B';
  if (x >= 10) return Math.round(x) + 'M';
  return n && x < 0.1 ? Math.round(n / 1000) + 'K' : x.toFixed(1) + 'M';
};
PB.M1 = (n) => (n && n < 100000 ? Math.round(n / 1000) + 'K' : (n / 1e6).toFixed(1) + 'M');
PB.K = (n) => (n >= 1e6 ? (n / 1e6).toFixed(1) + 'M' : Math.round(n / 1000) + 'K');
PB.mid = (a) => { const s = a.slice().sort((x, y) => x - y); return s.length ? s[Math.floor(s.length / 2)] : 0; };
PB.plural = (n, one, many) => n + ' ' + (n === 1 ? one : many);
PB.sum = (a) => a.reduce((t, x) => t + x, 0);
/* whole percents that add up to 100 */
PB.whole = (a) => {
  const t = PB.sum(a);
  if (!t) return a.map(() => 0);
  const x = a.map((y) => 100 * y / t), n = x.map(Math.floor), left = 100 - PB.sum(n);
  x.map((y, i) => [y - n[i], i]).sort((p, q) => q[0] - p[0]).slice(0, left).forEach((y) => { n[y[1]]++; });
  return n;
};
/* a figure whose digits turn when it changes */
PB.roll = (v) => h`<span class="roll" role="img" aria-label="${v}">${String(v).split('').map((c) => (/\d/.test(c)
  ? h`<span class="dg" aria-hidden="true"><span class="dc" style="transform: translateY(-${+c * 10}%)"><i>0</i><i>1</i><i>2</i><i>3</i><i>4</i><i>5</i><i>6</i><i>7</i><i>8</i><i>9</i></span></span>`
  : h`<span aria-hidden="true">${c}</span>`))}</span>`;

/* ---------- shared pieces ---------- */
PB.ticket = (key) => (PB.state && Object.hasOwn(PB.state.tickets, key) ? PB.state.tickets[key] : PB.pastTicket(key));
PB.pastTicket = (key) => {
  for (const days of Object.values(PB.history)) { const row = days.tickets.find((t) => t.key === key); if (row) return row; }
  return null;
};
PB.showOf = (key) => { const t = PB.ticket(key); return t ? t.show : /^\d+$/.test(key) ? '#' + key : key; };
PB.titleOf = (key) => { const t = PB.ticket(key); return t ? t.title : ''; };
PB.releaseName = (release) => (release || '').replace(/^Version /, '');
PB.link = (key, label) => h`<button class="tl0" data-act="see" data-arg="${key}">${label === undefined ? PB.titleOf(key) || PB.showOf(key) : label}</button>`;
PB.key = (color, label, extra) => h`<span class="key"${extra || ''}><i style="background: ${color}"></i>${label}</span>`;
PB.keys = (list) => h`<div class="keys">${list}</div>`;
PB.section = (title, keys, body) => h`<section class="sec"><div class="sh"><h2>${title}</h2>${keys}</div>${body}</section>`;
/* what cannot be taken back asks once more */
PB.btn = (act) => (act.do.throw && PB.ui.sure !== act.do.throw ? h`<button class="btn" data-key="${act.t}" data-act="sure" data-arg="${act.do.throw}">${act.t}</button>` : h`<button class="btn${act.main ? ' pri' : ''}" data-key="${act.t}" data-do="${JSON.stringify(act.do)}">${act.do.throw ? 'Yes, throw it away' : act.t}</button>`);
PB.actFor = (key, word) => { const t = PB.ticket(key); return t && (t.acts || []).find((a) => a.do && a.do.answer === word); };
PB.safeUrl = (url) => (/^https:\/\//.test(url || '') ? url : '');
PB.rem = () => parseFloat(getComputedStyle(document.documentElement).fontSize);
/* the stylesheet alone says when the page folds for a phone: later or sooner with the size of the text */
PB.narrow = () => getComputedStyle(document.getElementById('app')).getPropertyValue('--fold').trim() === 'phone';
PB.ranges = () => (PB.ui.view === 'history' || PB.ui.view === 'usage' ? [3, 6, 12, 24, 168, 720] : [3, 6, 12, 24]);
/* the hours shown: only History and Usage go past a day */
PB.hours = () => { const r = PB.ui.r || (PB.narrow() ? 3 : 12); return PB.ranges().includes(r) ? r : 24; };
PB.WORDS = { 3: '3 hours', 6: '6 hours', 12: '12 hours', 24: '24 hours', 168: '7 days', 720: '30 days' };
/* one of a few: each part is [label, chosen, attributes]. The highlight slides under the chosen one */
PB.seg = (label, parts, look) => h`<div class="seg ${look || ''}" role="group" aria-label="${label}"><i class="on"></i>${parts.map(([name, on, attributes]) => h`<button data-key="${name}" aria-pressed="${String(on)}" ${attributes}>${name}</button>`)}</div>`;
PB.act = (act, arg) => h`data-act="${act}" data-arg="${arg}"`;
PB.rangeControl = () => PB.seg('Time range', PB.ranges().map((x) => [x > 24 ? x / 24 + ' d' : x + ' h', PB.hours() === x, PB.act('range', x)]));
/* how the page looks, in Settings and in the demo's sidebar */
PB.LOOKS = { color: ['Color', [['green', 'Green'], ['blue', 'Blue']]], look: ['Look', [['auto', 'System'], ['light', 'Light'], ['dark', 'Dark']]], text_size: ['Text size', [['small', 'Small'], ['standard', 'Standard'], ['large', 'Large'], ['xlarge', 'Extra large']]] };
PB.looks = (name, look) => {
  const [label, choices] = PB.LOOKS[name], now = PB.state.settings[name];
  if (name === 'text_size') return PB.options(name, now, choices, label);
  return PB.seg(label, choices.map(([v, t]) => [t, now === v, h`data-do="${JSON.stringify({ set: { [name]: v } })}"`]), look);
};
PB.refreshButton = () => h`<button class="btn ib" data-do="${JSON.stringify({ refresh: true })}" aria-label="Refresh" title="Read the issues and GitHub again now">${PB.icon('<path d="M16 10a6 6 0 1 1-1.75-4.25L16 7.5"></path><path d="M16 3.75V7.5h-3.75"></path>')}</button>`;
PB.pauseButton = () => h`<button class="btn pz" data-do="${JSON.stringify({ pause: !PB.state.paused })}">${PB.icon(PB.state.paused ? '<path d="M6.5 4.5v11l9-5.5z"></path>' : '<rect x="4.5" y="4" width="3.6" height="12" rx="1.2"></rect><rect x="11.9" y="4" width="3.6" height="12" rx="1.2"></rect>')}${PB.state.paused ? 'Resume' : 'Pause'}</button>`;
/* Stop all sits beside Pause. It asks once more, in a card of its own, so nothing beside it moves */
PB.stopButton = () => h`<button class="btn pz" data-key="stop-all" data-act="stop-ask" aria-expanded="${String(!!PB.ui.stopping)}"${PB.state.running + PB.state.merging > 0 ? '' : PB.raw(' disabled')}>${PB.icon('<rect x="4.5" y="4.5" width="11" height="11" rx="1.8"></rect>')}Stop all</button>`;
PB.stopCard = () => PB.ui.stopping && PB.state.running + PB.state.merging > 0 && h`<section class="you" aria-label="Stop all" data-key="stop-card"><div class="ask"><div class="g"><h3>Stop every running issue?</h3><p>Their work is saved. Nothing new starts until you press Resume. Then they go on. A change that you approved still merges.</p></div><div class="bts"><button class="btn pri" data-key="stop" data-do="${JSON.stringify({ stop_all: true })}">Stop all</button><button class="btn" data-key="keep" data-act="stop-ask">Let them run</button></div></div></section>`;

/* gray shapes where numbers will be: the cards and their names are there already, so nothing jumps when the numbers come */
PB.BONES = { chart: '<i class="tallest"></i>', lines: '<i></i><i style="width: 82%"></i><i style="width: 64%"></i>' };
PB.bones = (parts) => h`<p class="hush" role="status">${PB.down || 'Reading the numbers'}</p>${parts.map(([name, shape]) => PB.card('bones-' + (name || shape), name, h`<div class="bones" aria-hidden="true">${PB.raw(PB.BONES[shape])}</div>`))}`;

/* ---------- the frame ---------- */
PB.icon = (body) => h`<svg class="ic" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">${PB.raw(body)}</svg>`;
PB.LOGO = h`<svg class="logo" viewBox="0 0 34 24" fill="var(--ink)" aria-hidden="true"><rect x="4.5" y="1.5" width="2.6" height="4.2" rx="0.8"></rect><rect x="3" y="5" width="8" height="6.6" rx="1.4"></rect><path d="M1 12.6h14.4v6H4.6A3.6 3.6 0 0 1 1 15z"></path><rect x="17" y="12.6" width="7.2" height="6" rx="1"></rect><rect x="25.8" y="12.6" width="7.2" height="6" rx="1"></rect><rect x="1" y="21" width="32" height="1.6" rx="0.8"></rect></svg>`;
PB.PAGES = [
  ['overview', 'Overview', '<rect x="3" y="3" width="6" height="7" rx="1.5"></rect><rect x="11" y="3" width="6" height="4" rx="1.5"></rect><rect x="3" y="13" width="6" height="4" rx="1.5"></rect><rect x="11" y="10" width="6" height="7" rx="1.5"></rect>'],
  ['queue', 'Queue', '<path d="M3.5 5h13M3.5 10h13M3.5 15h8"></path>'],
  ['history', 'History', '<circle cx="10" cy="10" r="7"></circle><path d="M10 6v4.2l2.8 1.8"></path>'],
  ['usage', 'Usage', '<path d="M4.5 16.5v-5M10 16.5v-13M15.5 16.5v-8"></path>'],
  ['mac', 'This Mac', '<rect x="4" y="4" width="12" height="8.5" rx="1.5"></rect><path d="M2 16h16"></path>'],
  ['settings', 'Settings', '<path d="M3 6.5h7M14.5 6.5H17M3 13.5h2.5M10 13.5h7"></path><circle cx="12.2" cy="6.5" r="2.1"></circle><circle cx="7.8" cy="13.5" r="2.1"></circle>'],
];
/* the bell opens the list of what merged, and counts what is new in it. A question for the owner is counted on Overview */
PB.bell = () => {
  const n = PB.state.merged.new, words = `Merged, ${n || 'nothing'} new`;
  return h`<button class="bell" data-key="bell" data-act="bell" aria-label="${words}" title="${words}" aria-expanded="${String(PB.ui.open && PB.ui.sel === 'merged')}">${PB.icon('<path d="M10 3a4.6 4.6 0 0 0-4.6 4.6c0 4-1.6 5.2-1.6 5.9h12.4c0-.7-1.6-1.9-1.6-5.9A4.6 4.6 0 0 0 10 3z"></path><path d="M8.3 16.2a1.9 1.9 0 0 0 3.4 0"></path>')}<span class="bn">${n > 99 ? '99+' : n || ''}</span></button>`;
};
PB.nav = () => {
  const S = PB.state, asks = S.questions.filter((q) => !q.said && q.key).length, line = S.queue.ready.length + S.queue.waiting.length;
  const count = { overview: asks || '', queue: line || '' };
  return h`<nav aria-label="Pages"><i class="nav-on" style="--at: ${PB.PAGES.findIndex((p) => p[0] === PB.ui.view)}"></i>${PB.PAGES.map(([id, name, icon]) => h`<button class="nav" data-act="go" data-arg="${id}" aria-current="${PB.ui.view === id ? 'page' : 'false'}">${PB.icon(icon)}<span class="nt">${name}</span><span class="nc${id === 'overview' ? ' ask-n' : ''}">${count[id]}</span></button>`)}</nav>`;
};
PB.GITHUB = 'https://github.com/patrickjraymond/pushboat'; PB.DOCS = 'https://pushboat.dev/';
PB.out = (words, url) => h`<a class="btn" href="${url}" target="_blank" rel="noopener">${words}</a>`;
PB.version = (S) => S.version + (S.build ? ` (${S.build})` : '');
PB.foot = () => {
  const S = PB.state;
  const pick = (name, control) => h`<div class="dl"><span>${name}</span>${control}</div>`;
  const demo = S.demo && h`<div class="dm" data-key="demo"><p>Demo, a made-up project</p>${pick('Situation', PB.options('situation', S.situation, S.situations.map((s) => [s, s]), 'Situation'))}${Object.keys(PB.LOOKS).map((name) => pick(PB.LOOKS[name][0], PB.looks(name, 'full')))}${PB.out('Star on GitHub', PB.GITHUB)}</div>`;
  const line = PB.down || PB.note, short = S.demo && !line && !PB.narrow() && window.innerHeight < 49.5 * PB.rem();
  const ages = short ? '' : line ? h`<span class="down" role="status">${line}</span>` : S.ages.map(([what, at]) => h`<div><span>${what}</span> <span>${PB.ago(S.now - at)}</span></div>`).concat(h`<div><span>Version</span> <span>${PB.version(S)}</span></div>`);
  const closed = PB.closed(), side = closed ? 'Open the sidebar' : 'Close the sidebar';
  return [h`<div class="foot" data-key="foot">${demo}${ages !== '' && h`<div class="ages mu" data-key="ages">${ages}</div>`}</div>`, h`<button class="nav side-t" data-key="side" data-act="side" aria-expanded="${String(!closed)}">${PB.icon('<rect x="3" y="4" width="14" height="12" rx="2.5"></rect><path d="M8 4v12"></path>')}<span class="nt">${side}</span></button>`];
};
PB.frame = () => {
  const S = PB.state, view = PB.ui.view;
  return h`<div class="lay"><aside class="rail" aria-label="${S.name}"><div class="brand">${PB.LOGO}<div><b>${S.name}</b><div class="mu fs">${S.repo}</div></div>${PB.bell()}</div>${PB.nav()}${PB.foot()}</aside><main class="panel" data-key="main-${view}">${PB.views[view]()}</main></div>${PB.panel()}`;
};

/* ---------- drawing and the address ---------- */
PB.render = () => {
  const app = document.getElementById('app'), setup = PB.ui.view === 'setup', chosen = PB.state && PB.state.settings;
  if (chosen) Object.assign(document.documentElement.dataset, { color: chosen.color, look: chosen.look, text: chosen.text_size });
  if (setup) { PB.paint(app, PB.setup()); PB.selects(app); PB.settle(); return; }
  if (!PB.state) { PB.paint(app, h`<p class="wait mu" role="status">${PB.down}</p>`); return; }
  app.style.setProperty('--p', ((PB.ui.hov === null ? 71 : PB.ui.hov) + 0.5) / 72);
  PB.paint(app, PB.frame());
  PB.selects(app);
  PB.settle();
};
/* the sidebar, kept by this browser when it may */
PB.closed = () => document.documentElement.dataset.side === 'closed';
PB.side = (closed) => {
  if (closed) document.documentElement.dataset.side = 'closed'; else delete document.documentElement.dataset.side;
  try { localStorage.setItem('pushboat-side', closed ? 'closed' : 'open'); } catch (e) { /* storage can be refused */ }
  PB.ui.tips = {};
  PB.render();
};
PB.readAddress = () => {
  const [view, query] = location.hash.slice(1).split('?'), q = new URLSearchParams(query || ''), ui = PB.ui;
  ui.view = view === 'setup' || PB.PAGES.some((p) => p[0] === view) ? view : 'overview';
  ui.r = +q.get('r') || ui.r;
  ui.sel = q.get('t') || '';
  ui.open = !!ui.sel;
};
PB.writeAddress = () => {
  const ui = PB.ui, q = new URLSearchParams();
  if (ui.r) q.set('r', ui.r);
  if (ui.open && ui.sel) q.set('t', ui.sel);
  const next = '#' + ui.view + (String(q) ? '?' + q : '');
  if (location.hash !== next) history.replaceState(null, '', next);
};
PB.top = () => document.querySelectorAll('.lay, .panel').forEach((x) => { x.scrollTop = 0; });
PB.go = (view) => {
  PB.ui.sure = '';
  Object.assign(PB.ui, { view, tips: {}, hov: null, open: false, saved: false, stopping: false, merge: '', repo: '' });
  PB.writeAddress(); PB.render(); PB.top(); PB.load();
  if (PB.asksSetup()) PB.refresh();
};
/* the keyboard goes into the panel when it opens and back to where it was when it closes */
PB.see = (sel) => {
  if (!PB.ui.open) PB.from = document.activeElement;
  Object.assign(PB.ui, { sel, open: true, tips: {} });
  PB.writeAddress(); PB.render();
  const close = document.querySelector('.dr .xb');
  if (close) close.focus({ preventScroll: true });
};
PB.shut = () => {
  const was = PB.ui.open;
  if (was && PB.ui.sel === 'merged' && PB.state.merged.new) PB.send({ seen: 'merged' }, undefined, null); /* one that came while the list was open */
  Object.assign(PB.ui, { open: false, tips: {} });
  PB.writeAddress(); PB.render();
  if (was && PB.from && PB.from.isConnected) PB.from.focus({ preventScroll: true });
};

/* ---------- reading and writing ---------- */
PB.why = (e) => (e.down ? 'Pushboat is not answering' : e.message);
/* setup's own answers are asked for on its page, and on the parts of Settings that show the same questions */
PB.asksSetup = () => PB.ui.view === 'setup' || (PB.ui.view === 'settings' && ['project', 'issues', 'agents'].includes(PB.ui.tab));
/* an answer that was asked for before the last press is old, so it is dropped */
PB.refresh = async () => {
  if (PB.busy.size) return;
  const turn = PB.turn, old = () => turn !== PB.turn;
  try {
    const setup = PB.asksSetup() && PB.call('GET', '/api/setup');
    if (setup) setup.catch(() => {}); /* it is awaited below, when the quick answer is on the page */
    const state = await PB.call('GET', '/api/state');
    if (old()) return;
    if (PB.state && PB.version(state) !== PB.version(PB.state)) return location.reload(); /* another version runs now, and this page is the old one's */
    Object.assign(PB, { state, down: '' });
    if (setup) {
      if (!PB.setupData) PB.render();
      const data = await setup.catch((e) => { if (PB.ui.view === 'setup' || e.down) throw e; PB.refused = PB.why(e); return null; });
      if (old()) return;
      PB.setupData = data;
    }
  } catch (e) { if (old()) return; PB.down = PB.why(e); }
  PB.render();
};
/* the longer histories are asked only while their view is open */
PB.load = async (again) => {
  const hours = PB.hours(), view = PB.ui.view;
  try {
    if (PB.ui.open && PB.ui.sel === 'merged' && (again || !PB.history[30])) { PB.history[30] = await PB.call('GET', '/api/history?days=30'); PB.render(); }
    if (view === 'history' && hours > 24 && (again || !PB.history[hours / 24])) PB.history[hours / 24] = await PB.call('GET', '/api/history?days=' + hours / 24);
    else if (view === 'usage' && (again || !PB.usage[hours])) PB.usage[hours] = await PB.call('GET', '/api/usage?hours=' + hours);
    else return;
  } catch (e) { if (!e.down) PB.say(e.message); return; }
  PB.render();
};
PB.say = (words) => {
  PB.note = words;
  clearTimeout(PB.noteTimer);
  PB.noteTimer = setTimeout(() => { PB.note = ''; PB.render(); }, 8000);
  PB.render();
};
/* What became of a press, in the control and the card it belongs to. A button answers itself: a check and one word take the
place of its label for a moment. A reason takes the line that already explains the control, in red, and stays until the next
press. A switch, a list and a choice show their new value, which is their answer. */
PB.DONE = { set: 'Saved', broke: 'Saved', answer: 'Done', fix: 'Done', rerun: 'Started', refresh: 'Read again', newest: 'Looked',
  setup: { claude_token: 'Saved', linear_key: 'Connected', install: 'Opened', open: 'Opened', test: 'Started', lower: 'Started', get_claude: 'Started', sign_in: 'Started', folder: 'Added', prepare: 'Added', close: 'Removed', practice: 'Created', look: 'Read again' } };
PB.wordFor = (action) => {
  const [table, sent, other] = action.setup ? [PB.DONE.setup, action.setup, 'Saved'] : [PB.DONE, action, 'Done'];
  return table[Object.keys(sent).find((name) => Object.hasOwn(table, name))] || other;
};
PB.CONTROLS = '[data-do], [data-act], [data-change]';
PB.HINTS = '.hint, .set > .g > .mu, .ln > .g > .fs, .ask > .g > p, .sf > p, .dst, .dn, .said-top, .top .hq, .su2 > header > p';
PB.nameOf = (el) => el.dataset.do || [el.dataset.act, el.dataset.arg, el.dataset.change, el.dataset.change && el.getAttribute('value')].join('|');
PB.where = () => [PB.ui.view, PB.ui.view === 'settings' && PB.ui.tab, PB.ui.view === 'setup' && PB.ui.step, PB.ui.open && PB.ui.sel].join();
PB.spot = (el) => el && { el, name: PB.nameOf(el), card: PB.keyOf(el.closest('.sec') || el), room: el.offsetWidth, where: PB.where() };
PB.tell = (spot, ok, words, calm) => { /* calm: nothing is wrong, and it is not done yet */
  if (!spot) { if (!ok) PB.say(words); return; }
  clearTimeout(PB.toldTimer);
  PB.told = { ...spot, ok, words, calm, n: PB.turn, where: PB.where() };
  if (ok || calm) PB.toldTimer = setTimeout(PB.hush, ok ? 2400 : 8000);
  document.getElementById('told').textContent = words;
  PB.render();
};
PB.hush = () => { clearTimeout(PB.toldTimer); if (PB.told) { PB.told = null; PB.render(); } };
PB.CHECK = PB.raw('<svg class="ic ck-in" viewBox="0 0 20 20" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4.5 10.5l3.6 3.6 7.4-8"></path></svg>');
/* the line that explains a control: in the smallest part of the page around it that has one, and the last one above it */
PB.hintOf = (root, el, card) => {
  for (let part = el; part && part.querySelectorAll; part = part.parentNode) {
    const hints = [...part.querySelectorAll(PB.HINTS)];
    if (hints.length) return hints.filter((x) => x.closest('.fld') === part || x.compareDocumentPosition(el) & 4).pop() || hints[0];
  }
  const same = card && [...root.querySelectorAll('.sec')].find((x) => PB.keyOf(x) === card);
  return (same && same.querySelector(PB.HINTS)) || root.querySelector('.top .hq');
};
PB.textWidth = (words) => {
  PB.ruler = PB.ruler || document.createElement('canvas').getContext('2d');
  PB.ruler.font = `500 ${getComputedStyle(document.getElementById('app')).fontSize} Inter, system-ui, sans-serif`;
  return PB.ruler.measureText(words).width;
};
/* writes the answer into what is about to be painted. The button keeps its width, so a word that has no room is left out */
PB.writeAnswer = (root) => {
  const t = PB.told;
  if (!t) return;
  if (t.where !== PB.where()) { PB.told = null; return; }
  const el = [...root.querySelectorAll(PB.CONTROLS)].find((x) => PB.nameOf(x) === t.name);
  if (t.ok) {
    if (!el || !el.matches('.btn') || el.closest('.stepr')) return;
    const fits = !t.room || PB.textWidth(t.words) + 2.625 * PB.rem() <= t.room; /* the check, its gap and a little at each side */
    el.classList.add('did');
    if (t.room) el.setAttribute('style', `width: ${t.room}px`);
    el.innerHTML = PB.str(h`<span class="new" data-key="did-${t.n}">${PB.CHECK}${fits ? t.words : ''}</span>`);
    return;
  }
  const hint = PB.hintOf(root, el, t.card), field = el && el.closest('.fld');
  if (!hint) { PB.note = t.words; return; }
  if (!t.calm) hint.classList.add('bad');
  hint.innerHTML = PB.str(h`<span class="new" data-key="bad-${t.n}">${t.words}</span>`);
  if (field) field.querySelector('input').setAttribute('aria-invalid', 'true');
};
/* A press shows at once: its control is marked until the answer is on the page, and `choice` is what setup shows meanwhile.
Of several presses under way only the last one's answer is drawn. After a refusal setup shows what the program has.
It gives back whether the press was taken. */
PB.send = async (action, choice, spot = PB.spot(PB.pressed)) => {
  const key = JSON.stringify(action);
  if (PB.busy.has(key)) return false;
  const turn = ++PB.turn, last = () => turn === PB.turn;
  let done = false, wrong = '';
  if (spot) PB.hush();
  PB.busy.set(key, spot && spot.el);
  if (choice) PB.setupData = { ...PB.setupData, ...choice };
  PB.render();
  try {
    try {
      const state = await PB.call('POST', '/api/do', action);
      done = true;
      PB.down = '';
      if (last()) PB.state = state;
    } catch (e) { wrong = PB.why(e); if (e.down) throw e; }
    if (done && action.stop_all) PB.ui.stopping = false;
    if (done && action.ready) { Object.assign(PB.ui, { picked: {}, more: false }); PB.ui.r = PB.ui.r || (PB.state.events.length ? 0 : 3); PB.go('overview'); }
    if (done && 'broke' in action) for (const days of Object.keys(PB.history)) PB.history[days] = await PB.call('GET', '/api/history?days=' + days);
    if (PB.asksSetup()) {
      const data = await PB.call('GET', '/api/setup');
      if (last()) PB.setupData = data;
    }
  } catch (e) {
    if (e.down) PB.down = PB.why(e); else PB.say(e.message);
  }
  PB.busy.delete(key);
  if (!last() && !PB.busy.size) PB.refresh();
  PB.render();
  if (done && action.refresh && PB.state.late) PB.tell(spot, false, `Pushboat is still reading, since ${PB.clock(PB.state.late)}. This page changes when it is done.`, true);
  else if (spot || (wrong && !PB.down)) PB.tell(spot, done, done ? PB.wordFor(action) : wrong + (/[.?!]$/.test(wrong) ? '' : '.'));
  if (PB.ui.view === 'usage' || PB.ui.view === 'history') PB.load(true);
  return done;
};

/* ---------- events, caught once ---------- */
Object.assign(PB.acts, {
  go: (arg) => PB.go(arg),
  see: (arg) => { PB.ui.back = PB.ui.open && (PB.ui.sel === 'merged' || PB.ui.back); PB.see(arg); },
  shut: () => PB.shut(),
  side: () => PB.side(!PB.closed()),
  'stop-ask': () => { PB.ui.stopping = !PB.ui.stopping; PB.render(); },
  range: (arg) => {
    Object.assign(PB.ui, { r: +arg, tips: {}, hov: null, ask: '', answers: null, copied: false, saved: false });
    PB.writeAddress(); PB.render(); PB.load();
  },
});
/* PB.pressed is the control of this press while its code runs, so whatever that sends can answer there */
PB.pressing = (el, run) => { PB.pressed = el; try { return run(); } finally { PB.pressed = null; } };
PB.onClick = (e) => {
  const tipped = e.target.closest('[data-tip]');
  const el = e.target.closest('[data-do], [data-act]');
  if (tipped && (!el || tipped.contains(el))) PB.pin(tipped);
  if (!el) return;
  if (el.dataset.do) {
    const action = JSON.parse(el.dataset.do);
    if (action.go) { if (action.tab) PB.ui.tab = action.tab; return PB.go(action.go); }
    if (el.dataset.drop) delete PB.ui.tips[el.dataset.drop];
    const answer = action.answer;
    PB.ui.tint = answer === 'first' || answer === 'back' ? action.key : '';
    return PB.pressing(el, () => PB.send(action));
  }
  if (PB.acts[el.dataset.act]) PB.pressing(el, () => PB.acts[el.dataset.act](el.dataset.arg, el));
};
PB.onChange = (e) => {
  const el = e.target, name = el.dataset.change;
  if (name && PB.acts[name]) PB.pressing(el, () => PB.acts[name](el.type === 'checkbox' ? el.checked : el.value, el));
};
PB.onKey = (e) => {
  if (e.key === 'Escape' && (PB.ui.open || Object.values(PB.ui.tips).some(Boolean) || PB.ui.hov !== null)) {
    PB.ui.hov = null;
    PB.shut();
  } else if ((e.key === 'Enter' || e.key === ' ') && e.target.matches('[data-tip]:not(button)')) {
    e.preventDefault();
    PB.pin(e.target);
  }
};

/* opening the page: nothing is shown for half a second, and then the boat until the first answer. On the Mac itself the
answer is there long before that */
PB.slowly = (first) => setTimeout(() => {
  if (PB.state || PB.down || PB.opening) return;
  PB.opening = true;
  PB.boat({ ready: first, least: 1, open: () => { PB.opening = false; PB.render(); } });
}, 500);
PB.start = () => {
  const app = document.getElementById('app');
  app.addEventListener('click', PB.onClick);
  app.addEventListener('change', PB.onChange);
  app.addEventListener('input', (e) => { if (e.target.dataset.input) PB.acts[e.target.dataset.input](e.target.value); });
  window.addEventListener('keydown', PB.onKey);
  PB.pointing(app);
  window.addEventListener('hashchange', () => { PB.readAddress(); PB.ui.tips = {}; PB.render(); PB.top(); if (PB.ui.view === 'setup') PB.refresh(); else PB.load(); });
  window.addEventListener('resize', () => { PB.ui.tips = {}; PB.render(); PB.load(); }); /* a narrow page shows fewer hours, which may not be here yet */
  if (document.fonts) document.fonts.ready.then(() => PB.render()); /* words are measured, so again in their own font */
  PB.readAddress();
  PB.render();
  const first = PB.refresh();
  PB.slowly(first);
  first.then(() => {
    if (PB.state && PB.state.settings.started === false && !location.hash) { PB.ui.view = 'setup'; PB.writeAddress(); PB.refresh(); }
    PB.load();
  });
  let beat = 0;
  setInterval(async () => {
    if (document.hidden) return;
    await PB.refresh();
    if (++beat % 15 === 0) PB.load(true);
  }, 2000);
  document.addEventListener('visibilitychange', () => { if (!document.hidden) PB.refresh(); });
};
document.addEventListener('DOMContentLoaded', () => PB.start());
