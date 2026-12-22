/* The demo: every call is answered from a copy of the chosen situation, changed by what was pressed since. Loaded only
in the demo, after the data scripts have filled PB.demo.situations. A reload starts over. */
PB.demo = PB.demo || { situations: {} };
PB.sim = { name: '', ops: [], setupOps: [] };
/* color, look and text size: start.js put the kept ones into the page's first tag, and they outlive a change of situation */
PB.sim.looks = (({ color, look, text }) => ({ color, look, text_size: text }))(document.documentElement.dataset);
PB.sim.keep = () => { try { localStorage.setItem('pushboat-demo', Object.values(PB.sim.looks).join(' ')); } catch (e) { /* storage can be refused */ } };
PB.sim.data = () => PB.demo.situations[PB.sim.name] || Object.values(PB.demo.situations)[0];
PB.sim.copy = (x) => JSON.parse(JSON.stringify(x));

/* ---------- moving tickets about, in a copy of the state ---------- */
PB.sim.drop = (S, key) => Object.keys(S.queue).forEach((list) => { S.queue[list] = S.queue[list].filter((r) => r[0] !== key); });
PB.sim.act = (t, answer, key, main) => ({ t, do: { answer, key }, main: !!main });
PB.sim.place = (S, key, list, words) => {
  const t = S.tickets[key];
  PB.sim.drop(S, key);
  if (list === 'first') S.queue.ready.unshift([key, S.now]);
  else if (list === 'ready') S.queue.ready.push([key, S.now]);
  else S.queue[list].unshift([key, words]);
  if (t) Object.assign(t, { state: list === 'first' || list === 'ready' ? 'Ready' : words, acts: list === 'parked' ? [PB.sim.act('Start it', 'back', key)] : [PB.sim.act('Park', 'park', key)] });
};
PB.sim.free = (S) => {
  const taken = new Set(Object.values(S.tickets).filter((t) => t.end === null && t.lane && t.start !== null).map((t) => t.lane));
  return Array.from({ length: S.limit }, (_, i) => i + 1).find((L) => !taken.has(L));
};
/* starts a ticket in a free lane, or puts it at the front of the line; says which */
PB.sim.start = (S, key) => {
  const L = PB.sim.free(S), t = S.tickets[key];
  if (!L || !t) { PB.sim.place(S, key, 'first'); return 'is next'; }
  PB.sim.drop(S, key);
  Object.assign(t, { lane: L, start: S.now - 60, end: null, result: '', state: `Being written in lane ${L}, 1 min so far`, path: [{ k: 'w', a: S.now - 60, b: null, slot: L, note: 'By Sonnet' }], tokens: 20000, fixes: 0, acts: [PB.sim.act('Stop it', 'stop', key)] });
  S.events.unshift([S.now - 60, key, 'started being written']);
  return 'started';
};
PB.sim.end = (S, key, result, words) => {
  const t = S.tickets[key];
  t.path.forEach((g) => { if (g.b === null) g.b = S.now; });
  Object.assign(t, { end: t.end === null ? S.now : t.end, result, state: words, acts: [] });
};
PB.sim.cell = (S, key, code) => S.releases.forEach((r) => r.cells.forEach((c) => { if (c[0] === key) c[1] = code; }));

/* a split makes two tickets, the second waiting for the first */
PB.sim.split = (S, key) => {
  const names = ['Save a county map to the phone', 'Open a saved map with no signal'];
  const known = Object.keys(S.tickets).find((k) => S.tickets[k].title === names[0]);
  const first = known || String(Math.max(...Object.keys(S.tickets).map(Number).filter(Boolean)) + 1), second = String(+first + 1);
  [first, second].forEach((k, i) => {
    S.tickets[k] = S.tickets[k] || { show: '#' + k, title: names[i], goal: names[i] + '.', release: S.tickets[key].release, url: '', state: '', lane: null, start: null, end: null, result: '', first: true, path: [], fixes: 0, lines: 0, tokens: 0, acts: [] };
  });
  S.releases.forEach((r) => {
    const at = r.cells.findIndex((c) => c[0] === key);
    if (at < 0) return;
    r.cells = r.cells.filter((c) => c[0] !== first && c[0] !== second);
    r.cells.splice(r.cells.findIndex((c) => c[0] === key), 1, [first, 'o'], [second, 'o']);
  });
  const said = PB.sim.start(S, first);
  if (said === 'started') PB.sim.cell(S, first, 'w');
  PB.sim.place(S, second, 'waiting', `Waits for #${first} to merge`);
  Object.assign(S.tickets[key], { state: `Split into #${first} and #${second}`, acts: [] });
  return `#${first} ${said}`;
};

PB.sim.answer = (S, { answer, key }) => {
  const t = S.tickets[key];
  if (!t) return;
  const question = S.questions.find((q) => q.key === key && !q.said);
  const asked = question && question.buttons.find((b) => b.do.answer === answer);
  let said = '';
  if (asked && asked.t === 'Merge') {
    PB.sim.end(S, key, 'merged', `Merged at ${PB.clock(S.now)}, ${PB.span(S.now - t.start)} after it started`);
    PB.sim.cell(S, key, 'm');
    S.events.unshift([S.now, key, 'merged by you']);
    said = 'Merged';
  } else if (asked && asked.t === 'Hold') {
    PB.sim.place(S, key, 'parked', 'Held by you, its pull request stays open');
    PB.sim.cell(S, key, 'o');
    S.events.unshift([S.now, key, 'held by you']);
    said = 'Held';
  } else if (asked && asked.t === 'Split it') said = PB.sim.split(S, key);
  else if (asked) { said = `#${key} ${PB.sim.start(S, key)}`; PB.sim.cell(S, key, said.endsWith('started') ? 'w' : 'o'); }
  else if (answer === 'stop') { PB.sim.end(S, key, 'stopped', 'Stopped by you, work saved'); PB.sim.place(S, key, 'parked', 'Stopped by you, work saved'); S.events.unshift([S.now, key, 'was stopped by you']); }
  else if (answer === 'park') PB.sim.place(S, key, 'parked', 'Parked by you just now');
  else if (answer === 'back') PB.sim.place(S, key, 'ready', '');
  else if (answer === 'first') { PB.sim.place(S, key, 'first', ''); t.state = 'Ready, starts in the next free lane'; }
  if (question && said) Object.assign(question, { said, undo: { undo: key } });
};

PB.sim.fix = (S, name) => {
  const row = (head, change) => S.health.forEach((c) => { if (c.do && c.do.fix === head) Object.assign(c, { k: 'yes', w: 'Good', fix: '', do: null }, change); });
  if (name === 'lanes') {
    const question = S.questions.find((q) => q.buttons.some((b) => b.do.fix === 'lanes'));
    if (question) Object.assign(question, { said: `Lanes 5 and ${S.limit} close`, undo: { undo: 'lanes' } });
    S.limit = S.settings.lanes = 4;
    row('lanes', { head: 'Memory', text: 'Four lanes will use less of it.' });
  } else if (name === 'clean') {
    Object.assign(S.disks[0], { free: 448, parts: [25, S.disks[0].parts[1], S.disks[0].parts[2]] });
    row('clean', { head: 'Disk', text: '448 GB free. 36 GB of old lane folders cleaned up.' });
  } else if (name === 'awake') {
    S.settings.awake = true;
    row('awake', { head: 'Sleep', text: 'This Mac stays awake while a lane is running.' });
  }
};

PB.sim.headline = (S) => {
  const run = S.running, asks = S.questions.filter((q) => q.key && !q.said).length, free = Math.max(0, S.limit - run), lanes = (n) => PB.plural(n, 'lane', 'lanes');
  S.headline.lead = S.paused ? 'Paused.' : S.hold ? lanes(run) + ' holding.' : run ? lanes(run) + ' running.' : 'Nothing to do.';
  S.headline.rest = S.paused ? PB.plural(run, 'lane finishes its ticket', 'lanes finish their tickets') + ', then nothing new starts.'
    : asks ? PB.plural(asks, 'question', 'questions') + ' for you.' : S.hold ? S.hold.words
      : run ? (free && !S.queue.ready.length ? PB.plural(free, 'lane is', 'lanes are') + ' free and nothing can start.' : 'Nothing needs you.') : `All ${S.limit} lanes are free.`;
};

/* the state as it is after everything pressed so far */
PB.sim.state = () => {
  const S = PB.sim.copy(PB.sim.data().state);
  Object.assign(S.settings, PB.sim.looks);
  PB.state = PB.state || S; /* times are written in this Mac's zone */
  PB.sim.ops.forEach((op) => {
    if (op.answer) PB.sim.answer(S, op);
    else if (op.pause !== undefined) S.paused = op.pause;
    else if (op.fix) PB.sim.fix(S, op.fix);
    else if (op.set) { Object.assign(S.settings, op.set); if (op.set.lanes) S.limit = op.set.lanes; if (op.set.checks) S.checks = op.set.checks; }
    else if (op.rerun) S.builds.forEach((b) => b.steps.forEach((p) => { if (p.do && p.do.rerun === op.rerun) { Object.assign(p, { k: 'run', do: null, note: '' }); b.words = p.t + ' is running again.'; } }));
  });
  if (PB.sim.ops.length) {
    S.running = Object.values(S.tickets).filter((t) => t.end === null && t.start !== null).length;
    PB.sim.ops.forEach((op) => { if (op.answer && S.tickets[op.key] && !S.tickets[op.key].acts.some((a) => a.t === 'Undo')) S.tickets[op.key].acts.push({ t: 'Undo', do: { undo: op.key } }); });
    PB.sim.headline(S);
  }
  return S;
};

/* ---------- setup, questions for Claude, the spreadsheet ---------- */
PB.sim.setup = () => {
  const s = PB.sim.copy(PB.sim.data().setup), done = (need) => { s.needs = s.needs.filter((n) => n !== need); };
  const check = (start, change) => s.checks.forEach((c) => { if (c.head.startsWith(start)) Object.assign(c, { fix: '', do: null, main: false }, change); });
  PB.sim.setupOps.forEach((op) => {
    if (op.account) { s.account = op.account; done('choose an account'); }
    if (op.identity) { check('The agents', { k: 'yes', w: 'Created', head: 'The agents’ GitHub identity', text: 'Pushboat opens pull requests as birdlist-builder, on this one repository. Agents never hold its key.' }); done('create the agents’ identity'); }
    if (op.phone) check('Phone access', { k: 'yes', w: 'On', head: 'Phone access', text: 'This page opens on your own devices through Tailscale.' });
    if (op.repo) s.repo = op.repo;
    if (op.tracker) s.tracker = op.tracker;
    if (op.linear_key) s.linear.saved = true;
    if (op.lanes) s.lanes = op.lanes;
    if (op.merge) s.merge = op.merge;
    if (op.start) s.started = true;
  });
  done('paste the Linear key');
  if (s.tracker === 'linear' && !s.linear.saved) s.needs.push('paste the Linear key');
  return s;
};
PB.sim.answers = (u) => {
  const chat = u.chats[0], grown = chat && u.grow[chat.id];
  if (!chat) return [{ head: 'Leave it as it is.', text: 'There were no chats in this time.' }];
  const files = u.reread.sources.find((x) => x.name === 'Files and searches').lanes, saving = Math.round(files / 2 * u.reread.lanes / u.reread.tokens);
  const long = PB.whole(u.long.map((x) => x.runs))[2];
  const biggest = grown.starts
    ? { head: 'Split your biggest chat by topic.', text: `It grew to ${PB.K(chat.peak)} and used ${Math.round(100 * chat.tokens / u.chatTokens)}% of your chat tokens. Starting fresh at 200K avoids about ${PB.M(grown.saved)}. You would repeat some background each time.` }
    : { head: 'Your chats are a good length.', text: `The biggest one grew to ${PB.K(chat.peak)}, so starting fresh would save little.` };
  return [biggest, { head: 'Name the files in each ticket.', text: `Files and searches are ${files}% of what lanes re-read. Halving that avoids about ${saving}%. Writing a ticket takes you a little longer.` }, { head: 'Leave the length of your lanes as it is.', text: `Only ${long}% of runs passed 100K.` }];
};
PB.sim.sheet = () => {
  const rows = PB.sim.data().history.days[30].tickets;
  const cell = (v) => '"' + String(v).replace(/^([=+\-@])/, "'$1").replace(/"/g, '""') + '"';
  const names = ['ticket', 'title', 'release', 'result', 'start', 'end', 'fixes', 'lines', 'tokens'];
  return [names, ...rows.map((t) => [t.key, t.title, t.release, t.result, new Date(t.start * 1000).toISOString(), new Date(t.end * 1000).toISOString(), t.fixes, t.lines, t.tokens])].map((r) => r.map(cell).join(',')).join('\r\n');
};

/* ---------- the calls ---------- */
PB.call = async (method, path, body) => {
  const [route, query] = path.split('?'), value = +(query || '').split('=')[1];
  if (route === '/api/state') return PB.sim.state();
  if (route === '/api/history') return PB.sim.copy(PB.sim.data().history.days[value]);
  if (route === '/api/usage') return PB.sim.copy(PB.sim.data().usage.hours[value]);
  if (route === '/api/setup') return PB.sim.setup();
  if (route === '/api/ask') {
    await new Promise((done) => setTimeout(done, 1600));
    return { answers: PB.sim.answers(PB.sim.data().usage.hours[body.hours]) };
  }
  if (route === '/api/do') {
    const look = Object.keys(body.set || {}).filter((name) => name in PB.sim.looks);
    if (look.length) { Object.assign(PB.sim.looks, body.set); PB.sim.keep(); } else if (body.setup) PB.sim.setupOps.push(body.setup);
    else if (body.undo) PB.sim.ops = PB.sim.ops.filter((op) => (body.undo === 'lanes' ? op.fix !== 'lanes' : op.key !== body.undo));
    else PB.sim.ops.push(body);
    return PB.sim.state();
  }
  throw new Error('The demo has no such call.');
};
PB.download = () => {
  const url = URL.createObjectURL(new Blob(['\ufeff' + PB.sim.sheet()], { type: 'text/csv' }));
  Object.assign(document.createElement('a'), { href: url, download: 'history.csv' }).click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};
PB.acts.situation = async (name) => {
  Object.assign(PB.sim, { name, ops: [], setupOps: [] });
  Object.assign(PB, { history: {}, usage: {}, lastUsage: null });
  Object.assign(PB.ui, { tips: {}, hov: null, open: false, sel: '', ask: '', answers: null });
  PB.writeAddress();
  await PB.refresh();
  PB.load();
};
