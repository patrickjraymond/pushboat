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
/* marked ready and taken back: an issue moves between the open list and the line */
PB.sim.ready = (S, keys) => keys.forEach((key) => {
  const one = S.open.find((t) => t.key === key);
  if (!one) return;
  S.open = S.open.filter((t) => t !== one);
  S.tickets[key] = { show: one.show, title: one.title, goal: one.title + '.', release: one.release, url: '', priority: one.priority, state: '', lane: null, start: null, end: null, result: '', first: true, path: [], fixes: 0, lines: 0, tokens: 0, acts: [] };
  if (PB.sim.start(S, key) !== 'started') { PB.sim.place(S, key, 'ready', ''); S.tickets[key].acts = [{ t: 'Take back', do: { take: [key] }, main: false }]; }
});
PB.sim.take = (S, keys) => keys.forEach((key) => {
  const t = S.tickets[key];
  if (!t) return;
  PB.sim.drop(S, key);
  S.open.unshift({ key, show: t.show, title: t.title, release: t.release, url: '', priority: t.priority || '', stop: '', after: [] });
  if (t.start === null || t.end === null) delete S.tickets[key];
});
PB.sim.drop = (S, key) => Object.keys(S.queue).forEach((list) => { S.queue[list] = S.queue[list].filter((r) => r[0] !== key); });
PB.sim.act = (t, answer, key, main) => ({ t, do: { answer, key }, main: !!main });
PB.sim.place = (S, key, list, words) => {
  const t = S.tickets[key];
  PB.sim.drop(S, key);
  if (list === 'first') S.queue.ready.unshift([key, S.now]);
  else if (list === 'ready') S.queue.ready.push([key, S.now]);
  else S.queue[list].unshift([key, words]);
  if (t) Object.assign(t, { state: list === 'first' || list === 'ready' ? 'Ready' : words, acts: list === 'parked' ? [PB.sim.act('Continue', 'back', key), { t: 'Throw away', do: { throw: key }, main: false }] : t.start === null ? [{ t: 'Take back', do: { take: [key] }, main: false }] : [PB.sim.act('Park', 'park', key)] });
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
  /* one that was tested together with it in the merge line is tested alone now */
  Object.values(S.tickets).forEach((other) => { if (other.end === null && other.state.startsWith(`Being tested with ${t.show},`)) other.state = other.state.replace(t.show, 'the newest main branch'); });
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

/* the owner's word on a merge: it broke something, or it did not after all */
PB.sim.broke = (t, key, yes) => {
  if (t && yes !== t.state.endsWith('broke something')) Object.assign(t, { state: yes ? t.state + '. You said that it broke something' : t.state.replace('. You said that it broke something', ''),
    acts: [{ t: yes ? 'It broke nothing' : 'This broke something', do: { broke: key, is: !yes }, main: false }] });
};
PB.sim.answer = (S, { answer, key }) => {
  const t = S.tickets[key];
  if (!t) return;
  const question = S.questions.find((q) => q.key === key && !q.said);
  const asked = question && question.buttons.find((b) => b.do.answer === answer);
  let said = '';
  if (asked && (asked.t === 'Merge' || asked.t === 'Merge as it is')) {
    /* it goes into the merge line, behind what is tested there now. The time of the demo stands still, so it stays there */
    const ahead = Object.values(S.tickets).filter((o) => o.end === null && o.start !== null && !o.lane).length;
    Object.assign(t, { end: null, lane: null, acts: [], state: (ahead ? `In the merge line, ${PB.plural(ahead, 'is', 'are')} before it` : 'Being tested with the newest main branch, then merged') + `. ${PB.span(S.now - t.start)} so far` });
    PB.sim.cell(S, key, 'w');
    S.events.unshift([S.now, key, 'approved by you']);
    said = 'In the merge line';
  } else if (asked && asked.t === 'Hold') {
    PB.sim.place(S, key, 'parked', question.id.startsWith('part-') ? 'Held by you. Continue builds the rest' : 'Held by you. Continue asks about the merge again');
    PB.sim.cell(S, key, 'o');
    S.events.unshift([S.now, key, 'held by you']);
    said = 'Held';
  } else if (asked && asked.t === 'Send back') {
    PB.sim.start(S, key);
    PB.sim.cell(S, key, 'w');
    S.events.unshift([S.now, key, 'sent back by you']);
    said = 'Sent back';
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
  S.headline.lead = S.paused ? 'Paused.' : S.hold ? lanes(run) + ' holding.' : run ? lanes(run) + ' running.' : S.merging ? PB.plural(S.merging, 'change is', 'changes are') + ' on the way to merge.' : 'Nothing to do.';
  S.headline.rest = S.paused ? (run ? PB.plural(run, 'lane finishes its issue', 'lanes finish their issues') + ', then nothing new starts.' : 'Nothing new starts.')
    : asks ? PB.plural(asks, 'question', 'questions') + ' for you.' : S.hold ? S.hold.words
      : run ? (free && !S.queue.ready.length && S.queue.waiting.some(([, why]) => !why.startsWith('Waits for ')) ? PB.plural(free, 'lane is', 'lanes are') + ' free and nothing can start.' : 'Nothing needs you.') : `All ${S.limit} lanes are free.`;
};

/* the state as it is after everything pressed so far */
PB.sim.state = () => {
  const S = PB.sim.copy(PB.sim.data().state);
  if (PB.sim.setupOps.some((op) => op.start)) { /* setup was gone through here, so this is its first day */
    Object.assign(S, { tickets: {}, questions: [], events: [], tokens: [], releases: [], soon: [], backlog: [], builds: [], health: [], hold: null, paused: false, running: 0, merging: 0, fresh: !PB.sim.ops.some((op) => op.ready), queue: { ready: [], waiting: [], parked: [] } });
    Object.assign(S.settings, { lanes: 2 }, ...PB.sim.setupOps.filter((op) => op.lanes).map((op) => ({ lanes: op.lanes })));
    S.limit = S.settings.lanes;
    S.mac.rows = [];
    S.mac.now = [S.now, 0, 0, 6, 0, 0, 8, 1, {}];
  }
  Object.assign(S.settings, PB.sim.looks);
  PB.state = PB.state || S; /* times are written in this Mac's zone */
  PB.sim.ops.forEach((op) => {
    if (op.answer) PB.sim.answer(S, op);
    else if (op.ready) {
      PB.sim.ready(S, op.ready);
      if (op === PB.sim.ops[PB.sim.ops.length - 1]) S.questions.unshift({ id: 'begun', key: '', head: `You started ${PB.plural(op.ready.length, 'issue', 'issues')}.`, text: op.ready.length === 1 ? 'It has the ready label on GitHub now.' : 'They have the ready label on GitHub now.', buttons: [{ t: 'Undo', do: { take: op.ready }, main: false }], said: '', undo: null });
    } else if (op.take || op.throw) PB.sim.take(S, op.take || [op.throw]);
    else if (op.pause !== undefined) S.paused = op.pause;
    else if (op.newest) S.newest = { ...S.newest, at: S.now };
    else if (op.later) { S.newest = { ...S.newest, hidden: true }; S.questions = S.questions.filter((q) => q.id !== 'newer'); }
    else if (op.seen) S.merged = { ...S.merged, seen: S.now, new: 0 };
    else if (op.clear) S.merged = { seen: S.now, cleared: S.now, new: 0 };
    else if (op.stop_all) {
      S.paused = true;
      Object.keys(S.tickets).filter((key) => S.tickets[key].end === null && S.tickets[key].start !== null).forEach((key) => { PB.sim.end(S, key, 'stopped', 'Stopped by you, work saved'); PB.sim.place(S, key, 'first'); S.events.unshift([S.now, key, 'was stopped by you']); });
    }
    else if (op.fix) PB.sim.fix(S, op.fix);
    else if (op.set) { Object.assign(S.settings, op.set); if (op.set.lanes_disk !== undefined) S.settings.lane_disk.value = op.set.lanes_disk; if (op.set.lanes) S.limit = op.set.lanes; if (op.set.checks) S.checks = op.set.checks; }
    else if (op.broke) {
      PB.sim.broke(S.tickets[op.broke], op.broke, op.is);
      S.last.broke = new Set(PB.sim.ops.filter((one, n, all) => one.broke && one.is && !all.slice(n + 1).some((later) => later.broke === one.broke && !later.is)).map((one) => one.broke)).size;
    } else if (op.rerun) S.builds.forEach((b) => b.steps.forEach((p) => { if (p.do && p.do.rerun === op.rerun) { Object.assign(p, { k: 'run', do: null, note: '' }); b.words = p.t + ' is running again.'; } }));
  });
  if (PB.sim.ops.length) {
    const live = Object.values(S.tickets).filter((t) => t.end === null && t.start !== null);
    S.running = live.filter((t) => t.lane).length; /* a change in the merge line holds none */
    S.merging = live.length - S.running;
    PB.sim.ops.forEach((op) => { if (op.answer && S.tickets[op.key] && !S.tickets[op.key].acts.some((a) => a.t === 'Undo')) S.tickets[op.key].acts.push({ t: 'Undo', do: { undo: op.key } }); });
    PB.sim.headline(S);
    S.free = null;
  }
  return S;
};

/* ---------- setup, questions for Claude, the spreadsheet ---------- */
PB.sim.setup = () => {
  const s = PB.sim.copy(PB.sim.data().setup), words = Object.fromEntries(s.steps.map((x) => [x.id, x.need]));
  const row = (head, change) => s.checks.forEach((c) => { if (c.head === head) Object.assign(c, { fix: '', do: null, main: false }, change); });
  const need = (id, what) => { s.steps.find((x) => x.id === id).need = what; };
  const allow = 'Allow it to use your repository';
  PB.sim.setupOps.forEach((op) => {
    if (op.identity) { row('Create the name', { k: 'yes', w: 'Created', text: 'birdlist-3fa9-builder' }); row(allow, { k: 'warn', w: 'Needs you', fix: 'Allow it', do: { setup: { install: true } }, main: true }); }
    if (op.install) { row(allow, { k: 'yes', w: 'Allowed', text: `Pushboat uses only ${s.repo}. Agents never hold its key.` }); need('agents', ''); }
    if (op.repo) s.repo = op.repo;
    if (op.practice) s.repo = 'larkspur/birdlist';
    if (op.branch) s.main = op.branch;
    if (op.test) { Object.assign(s.test, { how: 'written', command: op.test, source: '.pushboat/check.md', trial: { command: op.test, state: 'passed', seconds: 4, text: '', better: '', lower: '' } }); need('tests', ''); }
    if (op.sandbox) s.sandbox.level = op.sandbox;
    if (op.claude_token) s.sandbox.token = 'saved';
    if (op.folder) s.sandbox.read = [...new Set([...s.sandbox.read, op.folder])];
    if (op.close) s.sandbox.read = s.sandbox.read.filter((f) => f !== op.close);
    for (const kit of ['apple', 'watch']) if (op[kit] !== undefined) s.sandbox[kit] = op[kit];
    if (op.tracker) s.tracker = op.tracker;
    if (op.linear_key) Object.assign(s.linear, { saved: true, teams: [['BIR', 'Birds'], ['WEB', 'Website']] });
    if (op.team) s.linear.team = op.team;
    if (op.label !== undefined) s.linear.label = op.label;
    if (op.prepare) { row('The ready label and an issue form', { k: 'yes', w: 'Added' }); words.github = ''; }
    if (op.ready) words.linear = '';
    if (op.disk !== undefined) s.disk.value = op.disk;
    if (op.lanes) s.lanes = op.lanes;
    if (op.merge) s.merge = op.merge;
    if (op.start) s.started = true;
  });
  if (s.tracker === 'github') need('issues', words.github === '' ? '' : words.issues);
  else {
    const line = (k, w, head, text, more) => ({ step: 'issues', k, w, head, text, fix: '', main: false, ...more }), l = s.linear;
    s.checks = s.checks.filter((c) => c.step !== 'issues');
    if (l.saved) s.checks.push(line('yes', 'Connected', 'Linear', 'The key is in the Keychain of this Mac.'));
    if (l.team) s.checks.push(words.linear === '' ? line('yes', 'Ready', 'The status Ready', 'Only the issues in it can start. No issue is in it now.')
      : line('warn', 'Needs you', 'A status named Ready', 'Your team needs one more status, so that only the issues you choose can start.', { fix: 'Add it', do: { setup: { ready: 'Ready' } }, main: true }));
    need('issues', !l.saved ? 'connect Linear' : !l.team ? 'choose a Linear team' : words.linear === '' ? '' : 'add the status Ready');
  }
  s.needs = s.steps.map((x) => x.need).filter(Boolean);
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
  return [biggest, { head: 'Name the files in each issue.', text: `Files and searches are ${files}% of what lanes re-read. Halving that avoids about ${saving}%. Writing an issue takes you a little longer.` }, { head: 'Leave the length of your lanes as it is.', text: `Only ${long}% of runs passed 100K.` }];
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
  if (route === '/api/history') {
    const past = PB.sim.copy(PB.sim.data().history.days[value]);
    PB.sim.ops.filter((op) => op.broke).forEach((op) => PB.sim.broke(past.tickets.find((t) => t.key === op.broke), op.broke, op.is));
    return past;
  }
  if (route === '/api/usage') return PB.sim.copy(PB.sim.data().usage.hours[value]);
  if (route === '/api/setup') return PB.sim.setup();
  if (route === '/api/ask') {
    await new Promise((done) => setTimeout(done, 1600));
    return { answers: PB.sim.answers(PB.sim.data().usage.hours[body.hours]) };
  }
  if (route === '/api/do') {
    const look = Object.keys(body.set || {}).filter((name) => name in PB.sim.looks);
    if (look.length) { Object.assign(PB.sim.looks, body.set); PB.sim.keep(); } else if (body.setup) PB.sim.setupOps.push(body.setup);
    else if (body.refresh) return PB.sim.state();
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
