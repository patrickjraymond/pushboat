/* Overview: the headline, five figures, what needs you, and one of each chart. */
PB.merged = (since) => Object.entries(PB.state.tickets).filter(([, t]) => t.result === 'merged' && t.end > since);
/* the graph on Overview is by job, from five-minute rows of [at, writers, reviewers, chats] */
PB.jobBins = () => {
  const rows = PB.state.tokens;
  return PB.binLabels(PB.twelve()).map((b) => {
    const a = Math.floor(b.a / 300) * 300, end = Math.floor(b.b / 300) * 300;
    const hit = rows.filter((r) => r[0] >= a && r[0] < end);
    return { ...b, v: [3, 2, 1].map((i) => PB.sum(hit.map((r) => r[i]))) };
  });
};
PB.JOBS = [['Chats', 'var(--ch)', 'c'], ['Reviewers', 'var(--c2)', 'r'], ['Writers', 'var(--c1)', 'w']];

PB.figures = () => {
  const S = PB.state, { T0 } = PB.window(), done = PB.merged(T0).map((x) => x[1]);
  const first = done.filter((t) => t.first).length, goal = S.settings.goal_minutes;
  const rows = S.tokens.filter((r) => r[0] + 300 > T0), all = PB.sum(rows.map((r) => r[1] + r[2] + r[3]));
  const chats = PB.whole([3, 2, 1].map((i) => PB.sum(rows.map((r) => r[i]))))[0];
  const others = PB.sum(rows.map((r) => r[4]));
  const typical = goal === 0 ? 'a typical issue' : 'goal: under ' + (goal === 60 ? '1 hour' : goal + ' min');
  const figs = [
    ['Lanes running', S.running, 'of ' + S.limit, [S.queue.ready.length > 0 && `${S.queue.ready.length} in the queue`, S.merging > 0 && `${S.merging} merging`].filter(Boolean).join(', ')],
    ['Merged', done.length, '', 'last ' + PB.WORDS[PB.hours()]],
    ['Start to merged', done.length ? Math.max(1, Math.round(PB.mid(done.map((t) => t.end - t.start - (t.waited || 0))) / 60)) : '–', done.length ? 'min' : '', typical],
    ['Tests passed first time', done.length ? Math.round(100 * first / done.length) + '%' : '–', '', done.length ? `${first} of ${done.length}` : 'nothing merged yet'],
    ['Tokens', PB.M(Math.round(all / 1e6) * 1e6 || all), '', others ? 'other chats: ' + PB.M(others) : chats + '% of it is chats'],
  ];
  return h`<div class="figs" data-key="figs">${figs.map(([label, value, unit, under]) => h`<div class="fg"><div class="mu">${label}</div><div class="fv">${PB.roll(value)}<span class="mu u">${unit}</span></div><div class="mu fs">${under}</div></div>`)}</div>`;
};

/* what stays true until the owner changes it: a protection that is off, with the way to its setting */
PB.standing = () => {
  const { merge, sandbox } = PB.state.settings, lines = [
    merge === 'auto' && ['“Do not ask me” is on. Most changes go in without a question to you.', 'work'],
    sandbox === 'light' && ['“Light” is on. Agents can read and change your files.', 'agents'],
    sandbox === 'off' && ['“Off” is chosen for agents. They can use this Mac as you can.', 'agents'],
  ].filter(Boolean);
  return lines.length > 0 && h`<p class="stand" data-key="standing">${lines.map(([words, tab]) => h`<span data-key="${tab}">${words} <button class="lk" data-do="${JSON.stringify({ go: 'settings', tab })}">Change this</button></span>`)}</p>`;
};

/* why lanes are free, and what would fill them */
PB.freeLanes = () => { const f = PB.state.free; return f && h`<p class="stand" data-key="free"><span>${f.text} ${f.button && h`<button class="lk" data-do="${JSON.stringify(f.button.do)}">${f.button.t}</button>`}</span></p>`; };

/* the agents' own words, behind a press */
PB.moreOf = (q) => (q.details || []).length > 0 && h`<button class="lk sd" data-act="show" data-arg="q-${q.id}" aria-expanded="${String(!!PB.ui.shown['q-' + q.id])}">${PB.ui.shown['q-' + q.id] ? 'Hide details' : 'Show details'}</button>`;
PB.detailsOf = (q) => PB.ui.shown['q-' + q.id] && h`<div class="qd" data-key="d-${q.id}">${q.details.map(([head, lines]) => h`<b>${head}</b><ul>${lines.map((line) => h`<li>${line}</li>`)}</ul>`)}</div>`;

/* a question stays where it is after it was answered, with what was said and Undo */
PB.questions = () => h`<section class="you" aria-label="For you" data-key="you">${PB.state.questions.map((q) => h`<div class="ask" data-key="${q.id}"><div class="g" style="opacity: ${q.said ? '0.6' : '1'}"><h3>${q.head}</h3><p>${q.text} ${q.command && h`<a class="lk" href="${PB.DOCS}changelog.html" target="_blank" rel="noopener">What is new</a>`} ${q.key && h`<button class="lk" data-act="see" data-arg="${q.key}">See ${PB.showOf(q.key)}</button>`} ${PB.moreOf(q)}</p>${q.command && h`<div class="cmd"><code>${q.command}</code></div>`}</div><div class="bts">${q.command && h`<button class="btn" data-key="copy" data-act="copy-words" data-arg="${q.command}">${PB.ui.copied === q.command ? 'Copied' : 'Copy the command'}</button>`}${!q.said && q.buttons.map(PB.btn)}${q.said && h`<span class="said" data-key="said">${q.said}</span>`}${q.said && q.undo && h`<button class="btn" data-key="undo" data-do="${JSON.stringify(q.undo)}">Undo</button>`}</div>${PB.detailsOf(q)}</div>`)}</section>`;

PB.events = (list) => list.map(([at, key, words]) => h`<div class="ln" data-key="${at}-${key}-${words}"><span class="mu et">${PB.clock(at)}</span><span><button class="tl0" data-act="see" data-arg="${key}"><b>${PB.showOf(key)}</b></button> ${words}</span></div>`);

PB.onDeck = () => {
  const S = PB.state, deck = S.queue.ready.slice(0, 4), parked = S.queue.parked.slice(0, 3);
  const next = deck.map(([key], i) => h`<div class="ln" data-key="${key}"><span class="mu nu">${i + 1}</span><span class="g">${PB.link(key)}</span><span class="mu">${PB.showOf(key)}</span><span class="mu">${PB.releaseName((PB.ticket(key) || {}).release)}</span></div>`);
  const held = parked.map(([key]) => {
    const start = PB.actFor(key, 'back');
    return h`<div class="ln" data-key="p${key}"><span class="g">${PB.link(key)}</span><span class="mu">${PB.showOf(key)}</span>${start && h`<button class="btn sm pk" data-do="${JSON.stringify(start.do)}">Start it</button>`}</div>`;
  });
  return h`${next}${!deck.length && h`<p class="none">No issue is ready.</p>`}<div class="sh s2" data-key="parked"><h2>Parked</h2></div>${held}${!parked.length && h`<p class="none" data-key="nopark">Nothing is parked.</p>`}`;
};

PB.views.overview = () => {
  if (PB.state.fresh) return PB.startPage();
  const S = PB.state, events = S.events.slice(0, 8), bins = PB.jobBins(), iso = PB.JOBS.some((p) => p[2] === PB.ui.iso) ? PB.ui.iso : '';
  const soon = S.soon.map(([priority, key]) => h`<div class="ln" data-key="${key}"><span class="pry">${priority}</span><span class="g">${PB.link(key)}</span><span class="mu">${PB.showOf(key)}</span></div>`);
  const part = (name, title, keys, body) => h`<section class="sec" data-key="${name}"><div class="sh"><h2>${title}</h2>${keys}</div>${body}</section>`;
  return h`<div class="top"><h1 class="g">${S.headline.lead} <span class="hq">${S.headline.rest}</span></h1><div class="top-c">${PB.rangeControl()}${PB.refreshButton()}${PB.pauseButton()}${PB.stopButton()}</div></div>${PB.stopCard()}${PB.freeLanes()}${PB.standing()}${PB.figures()}${S.questions.length > 0 && PB.questions()}${part('lanes', 'Lanes', PB.laneKeys(), PB.lanes())}${part('thismac', 'This Mac', PB.macKeys(), PB.macChart())}${part('disk', 'Disk space', PB.diskKeys(), PB.disks())}${S.releases.length > 0 && part('releases', 'Releases', PB.releaseKeys(), PB.releases())}<div class="two" data-key="now">${PB.section('Just happened', '', events.length ? PB.events(events) : h`<p class="none">Nothing has happened yet.</p>`)}${PB.section('On deck', '', PB.onDeck())}</div><div class="two" data-key="more">${PB.section('Tokens, ' + PB.EVERY[PB.hours()], PB.tokenKeys(bins, PB.JOBS, iso), PB.tokenChart(bins, PB.JOBS, iso))}${PB.section('Backlog', PB.backlogKeys(), PB.backlog())}</div><div class="two" data-key="builds">${S.builds.length > 0 && PB.section('Release builds', '', PB.builds())}${PB.section('Coming up', '', soon.length ? soon : h`<p class="none">Nothing else is waiting.</p>`)}</div>`;
};
