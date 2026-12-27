/* The panel on the side (a sheet on a phone): one ticket, what gets re-read, or how one chat grew. */
PB.DOING = { w: 'Writing', f: 'Fixing', r: 'In review', c: 'Checking', h: 'Holding' };
PB.DID = { w: 'Written', f: 'Fixed', r: 'Reviewed', c: 'Checked', h: 'Held' };
PB.close = h`<button class="btn xb" data-key="x" aria-label="Close" data-act="shut">✕</button>`;

/* ---------- one ticket ---------- */
PB.happened = (t) => {
  const now = PB.state.now, end = t.end === null ? now : t.end, whole = end - t.start || 1;
  const row = (key, at, what, note, took, live, width, color) => h`<div class="dp" data-key="${key}"><span class="mu">${PB.clock(at)}</span><span><b>${what}</b><br>${note}</span><span class="mu">${took}</span><span class="trk"><i class="${live ? 'live' : ''}" style="width: ${width}%; background: ${color}"></i></span></div>`;
  const steps = t.path.map((g, i) => {
    const live = g.b === null, took = (live ? now : g.b) - g.a;
    return row(i, g.a, (live ? PB.DOING : PB.DID)[g.k], g.note, PB.span(took), live, Math.max(2, 100 * took / whole), PB.COLOR[g.k]);
  });
  if (t.result === 'merged') steps.push(row('merged', t.end, 'Merged', t.lines ? PB.plural(t.lines, 'line', 'lines') + ' changed' : '', '', false, 0, 'var(--ink)'));
  return steps;
};
PB.ticketPanel = (key) => {
  const t = PB.ticket(key);
  if (!t) return h`<div class="dt"><div class="g"><div class="mu fs">${PB.showOf(key)}</div><h2>This issue is not on the page any more.</h2></div>${PB.close}</div>`;
  const has = (t.path || []).length > 0, url = PB.safeUrl(t.url), acts = t.acts || [];
  const figure = (v, label) => h`<span><b>${v}</b>${label}</span>`;
  const back = PB.ui.back && h`<button class="lk bk0" data-key="back" data-act="bell">Back to Merged</button>`;
  return h`${back}<div class="dt"><div class="g"><div class="mu fs">${t.show}, ${t.release || 'No release'}</div><h2>${t.title}</h2></div>${PB.close}</div><p class="dst">${t.state}</p>${acts.length > 0 && h`<div class="dac" data-key="acts">${acts.map(PB.btn)}</div>`}${has && h`<div class="d3" data-key="d3">${figure(PB.span((t.end === null ? PB.state.now : t.end) - t.start), t.end === null ? 'so far' : 'in all')}${figure(t.fixes, 'fix rounds')}${figure(PB.M1(t.tokens), 'tokens')}</div>`}<h3>What it asks for</h3><p data-key="goal">${t.goal || 'No goal line in the issue.'}</p>${has && h`<h3 data-key="happened">What happened</h3>${PB.happened(t)}`}${url && h`<a class="lk dgh" data-key="open" href="${url}" target="_blank" rel="noopener">${/^https:\/\/linear\.app\//.test(url) ? 'Open in Linear' : 'Open on GitHub'}</a>`}`;
};

/* ---------- what gets re-read ---------- */
PB.cards.src = (k) => {
  const u = PB.usageData(), x = u && u.reread.sources[+k[0]];
  if (!x) return null;
  return { t: x.name, s: x.note, rows: [{ n: 'Chats', v: PB.M(u.reread.chats * x.chats / 100), c: 'var(--ch)' }, { n: 'Lanes', v: PB.M(u.reread.lanes * x.lanes / 100), c: 'var(--c1)' }] };
};
PB.sources = (u) => {
  const list = u.reread.sources, most = Math.max(1, ...list.map((x) => Math.max(x.chats, x.lanes))), tip = PB.tipKey('src');
  const bar = (share, color) => h`<span class="sbb"><i style="width: calc((100% - 2.5rem) * ${(share / most).toFixed(3)}); background: ${color}"></i>${share}%</span>`;
  const rows = list.map((x, i) => h`<div class="sr" role="button" aria-label="${x.name}, ${x.chats}% of what chats re-read, ${x.lanes}% of what lanes re-read" ${PB.mark('src', i)} style="opacity: ${tip && +tip[0] !== i ? '0.35' : '1'}"><span>${x.name}</span>${bar(x.chats, 'var(--ch)')}${bar(x.lanes, 'var(--c1)')}</div>`);
  return h`<div class="ch" data-chart="src"><div class="sr srh" data-key="head"><span></span><span class="key"><i style="background: var(--ch)"></i>Chats ${PB.M(u.reread.chats)}</span><span class="key"><i style="background: var(--c1)"></i>Lanes ${PB.M(u.reread.lanes)}</span></div>${rows}${PB.pop('src')}</div>`;
};
PB.tipBlock = (share, head, text, more) => h`<div class="tp" data-key="${head}"><b>${share}%</b><div><b>${head}</b><p class="fs mu">${text}</p>${more}</div></div>`;
PB.askPart = (u) => {
  const ui = PB.ui, hold = PB.state.hold, held = !!hold && (hold.kind === 'limit' || hold.kind === 'weekly'), wait = ui.ask === 'wait';
  const note = held ? hold.words + (hold.after ? ` You can ask ${hold.after.replace(/^(at|on) /, 'after ')}.` : '') : 'One request, sent only when you click. It gets the counts on this page and none of your words.';
  const ask = wait ? 'Asking' : ui.ask === 'done' ? 'Ask again' : 'Ask Claude';
  const answers = ui.ask === 'done' && !held && h`<div class="an" data-key="answers" role="status">${ui.answers.map((a) => h`<div><b>${a.head}</b><p>${a.text}</p></div>`)}</div>`;
  const question = ui.sent && h`<div class="qq" data-key="sent">${u.reread.question.map((line) => h`<p>${line}</p>`)}</div>`;
  return h`<h3>Ask Claude</h3><p class="fs mu dn" data-key="note">${note}</p><div class="dac" data-key="ask"><button class="btn aq" data-act="ask"${held || wait || !u.reread.question.length ? PB.raw(' disabled') : ''}>${ask}</button><button class="btn aq" data-act="copy">${ui.copied ? 'Copied' : 'Copy the question'}</button></div>${answers}<button class="lk dgh" data-key="see" data-act="sent">${ui.sent ? 'Hide the question' : 'See the question'}</button>${question}`;
};
PB.rereadPanel = () => {
  const u = PB.usageData();
  const top = h`<div class="dt"><div class="g"><h2>What gets re-read</h2></div>${PB.close}</div><p class="dst">At every step, an agent reads its whole conversation again.</p>`;
  if (!u) return top;
  const r = u.reread;
  const tips = r.tips.map((t) => PB.tipBlock(t.share, t.head, t.text, t.link === 'rules' && h`<button class="lk" data-act="rules">Open the check rule</button>`));
  return h`${top}<div class="d3" data-key="d3"><span><b>${PB.M(r.tokens)}</b>re-read</span><span><b>${r.share}%</b>of all tokens</span><span><b>${r.weight}%</b>by weight</span></div><p class="fs mu dn" data-key="weight">By weight, a re-read token counts 0.05, a new one 1.75 and a written one 5.</p><h3>Where it comes from</h3>${PB.sources(u)}<h3>Worth changing</h3><p class="fs mu dn" data-key="share">The number is the share of re-reading each one could avoid.</p>${tips}${!tips.length && h`<p class="none">Nothing stands out in this time.</p>`}${PB.askPart(u)}`;
};

/* ---------- one chat, and how it grew: sizes are in thousands, one for each step ---------- */
PB.growth = (id) => {
  const u = PB.usageData(), chat = u && u.chats.find((c) => c.id === id), grown = chat && u.grow[id];
  if (!grown || !grown.sizes.length) return null;
  const n = grown.sizes.length, cells = Math.min(28, n);
  return { u, chat, grown, n, cells, at: (k) => Math.min(n - 1, Math.max(0, Math.round((k + 0.5) / cells * n - 0.5))) };
};
PB.cards.grow = (k) => {
  const g = PB.growth(PB.ui.sel.slice(5));
  if (!g) return null;
  const i = g.at(+k[0]), size = g.grown.sizes[i], before = i ? g.grown.sizes[i - 1] : 0;
  const why = !i ? 'All of it was there before any work began.' : g.grown.cuts.includes(i) ? `Just summarized, down from ${Math.round(before)}K.` : size - before >= 1 ? `${Math.round(size - before)}K was added since the step before.` : '';
  return { t: 'Step ' + (i + 1), s: Math.round(size) + 'K read again', f: why };
};
PB.growChart = (g) => {
  const { grown, n, cells } = g, { sizes, cuts } = grown, top = Math.ceil(Math.max(g.chat.peak / 1000, ...sizes) / 100) * 100 || 100;
  const x = (i) => (n > 1 ? i / (n - 1) : 0), y = (v) => (100 - 100 * v / top).toFixed(2), tip = PB.tipKey('grow');
  const line = sizes.map((v, i) => (i ? 'L' : 'M') + (1000 * x(i)).toFixed(1) + ' ' + y(v)).join('');
  const marks = cuts.map((c, i) => h`<span class="gz" data-key="cut${i}" style="left: ${100 * x(c)}%">${((cuts[i + 1] || n) - c) / n > 0.2 ? 'Summarized' : ''}</span>`);
  const steps = Array.from({ length: cells }, (_, k) => h`<span role="button" aria-label="Step ${g.at(k) + 1}, ${Math.round(sizes[g.at(k)])}K read again" ${PB.mark('grow', k)}><i style="opacity: ${tip && +tip[0] === k ? '1' : '0'}"></i></span>`);
  const axis = [[0, 'Step 1', 'none'], [50, 'Step ' + Math.round(n / 2), 'translateX(-50%)'], [100, 'Step ' + n, 'translateX(-100%)']];
  return h`<div class="ch gw" data-chart="grow"><div class="pp"><u class="lim"><em>${top}K</em></u>${top > 200 && h`<u class="lim dash" data-key="at200" style="top: ${100 - 100 * 200 / top}%"><em>200K</em></u>`}<svg viewBox="0 0 1000 100" preserveAspectRatio="none" aria-hidden="true"><path d="${line}L1000 100L0 100Z" fill="var(--c1)" opacity="0.14"></path><path class="pl" d="${line}" stroke="var(--c1)"></path></svg>${marks}<div class="pcs" data-key="cells">${steps}</div></div><div class="axis">${axis.map(([at, label, move]) => h`<span class="tk" style="left: ${at}%; transform: ${move}">${label}</span>`)}</div>${PB.pop('grow')}</div>`;
};
PB.chatPanel = (id) => {
  const g = PB.growth(id);
  if (!g) return h`<div class="dt"><div class="g"><div class="mu fs">Chat</div><h2>Not in this time range.</h2></div>${PB.close}</div>`;
  const { u, chat, grown, n } = g, times = ['', ' and was summarized once', ' and was summarized twice', ' and was summarized three times'][grown.cuts.length] ?? ` and was summarized ${grown.cuts.length} times`;
  const passed = grown.sizes[n - 1] > 200 || chat.peak > 200000;
  const worth = grown.starts > 0
    ? PB.tipBlock(grown.cut, 'Start a fresh chat at 200K', `It would have avoided ${PB.M(grown.saved)} of this chat’s ${PB.M(chat.all)}, with ${PB.plural(grown.starts, 'fresh start', 'fresh starts')}.`)
    : h`<p class="none">${passed ? 'It barely passed 200K, so a fresh start would have saved little.' : 'It stayed under 200K, so a fresh start would have saved little.'}</p>`;
  return h`<div class="dt"><div class="g"><div class="mu fs">Chat</div><h2>${chat.title}</h2></div>${PB.close}</div><p class="dst">It grew to ${PB.K(chat.peak)} over ${PB.plural(n, 'step', 'steps')}${times}.</p><div class="d3" data-key="d3"><span><b>${PB.M(chat.tokens)}</b>tokens in ${PB.WORDS[u.hours]}</span><span><b>${Math.round(100 * chat.tokens / (u.chatTokens || 1))}%</b>of the project’s chats</span><span><b>${chat.reread}%</b>re-read</span></div><h3>How it grew</h3><p class="fs mu dn" data-key="height">The height is what each step read again.</p>${PB.growChart(g)}<h3>Worth changing</h3>${worth}<button class="lk dgh" data-act="see" data-arg="reread">What gets re-read in every chat</button>`;
};

/* ---------- what merged, newest first: the last day from the state, and what is older from the history of 30 days ---------- */
PB.merges = () => {
  const now = Object.entries(PB.state.tickets).map(([key, t]) => ({ key, ...t })), seen = new Set();
  return [...now, ...(PB.history[30] || { tickets: [] }).tickets].filter((t) => t.result === 'merged' && t.end > Math.max(PB.state.merged.cleared, PB.state.now - 30 * 86400))
    .sort((a, b) => b.end - a.end).filter((t) => !seen.has(t.key) && seen.add(t.key));
};
PB.dayName = (t) => { const ago = PB.dayNumber(PB.state.now) - PB.dayNumber(t); return ago < 1 ? 'Today' : ago === 1 ? 'Yesterday' : `${PB.DAYS[PB.local(t).getUTCDay()]}, ${PB.date(t)}`; };
PB.mergedPanel = () => {
  const all = PB.merges(), list = PB.ui.all ? all : all.slice(0, 40), since = PB.ui.since === null ? PB.state.merged.seen : PB.ui.since;
  const fresh = all.filter((t) => t.end > since).length, days = [...new Set(list.map((t) => PB.dayName(t.end)))];
  const row = (t) => h`<div class="ln mg" data-key="${t.key}"><span class="dot${t.end > since ? ' new' : ''}"></span><span class="mu et">${PB.clock(t.end)}</span><span class="g">${PB.link(t.key, t.title)}</span><span class="mu">${t.show}</span></div>`;
  const said = !all.length ? 'There is nothing in this list. History has every merge.' : fresh ? `${fresh} new since you last looked.` : 'Nothing new since you last looked.';
  return h`<div class="dt"><div class="g"><h2>Merged</h2></div>${PB.close}</div><p class="dst">${said}</p>${all.length > 0 && h`<div class="dac" data-key="clear"><button class="btn" data-do="${JSON.stringify({ clear: 'merged' })}">Clear all</button></div>`}${days.map((day) => h`<h3 data-key="d-${day}">${day}</h3>${list.filter((t) => PB.dayName(t.end) === day).map(row)}`)}${all.length > list.length && h`<button class="lk dgh" data-key="all" data-act="all-merged">Show all ${all.length} from the last 30 days</button>`}`;
};
Object.assign(PB.acts, {
  bell: () => {
    if (!PB.ui.back) Object.assign(PB.ui, { since: PB.state.merged.seen, all: false }); /* what is new stays marked until the list is opened again */
    PB.ui.back = false;
    PB.see('merged');
    if (PB.state.merged.new) PB.send({ seen: 'merged' }, undefined, null); /* nobody asked for this one, so it says nothing */
    PB.load(true);
  },
  'all-merged': () => { PB.ui.all = true; PB.render(); },
});

PB.panel = () => {
  const sel = PB.ui.sel, open = PB.ui.open && !!sel;
  const kind = sel === 'merged' ? 'Merged' : sel === 'reread' ? 'What gets re-read' : sel.startsWith('chat:') ? 'Chat' : 'Issue';
  const body = !sel ? '' : sel === 'merged' ? PB.mergedPanel() : sel === 'reread' ? PB.rereadPanel() : sel.startsWith('chat:') ? PB.chatPanel(sel.slice(5)) : PB.ticketPanel(sel);
  return h`<div class="scrim ${open ? 'open' : ''}" data-act="shut"></div><aside class="dr ${open ? 'open' : ''}" aria-label="${kind}" aria-hidden="${String(!open)}"><div data-key="${sel || 'none'}">${body}</div></aside>`;
};
Object.assign(PB.acts, {
  rules: () => { PB.ui.tab = 'project'; PB.go('settings'); },
  sent: () => { PB.ui.sent = !PB.ui.sent; PB.render(); },
  copy: async () => {
    const spot = PB.spot(PB.pressed);
    try { await navigator.clipboard.writeText(PB.usageData().reread.question.join('\n')); } catch (e) { return PB.tell(spot, false, 'The browser did not let the page copy.'); }
    PB.ui.copied = true;
    PB.render();
  },
  ask: async () => {
    const hours = PB.hours(), spot = PB.spot(PB.pressed);
    PB.ui.ask = 'wait';
    PB.render();
    try {
      const { answers } = await PB.call('POST', '/api/ask', { hours });
      if (PB.hours() === hours && PB.ui.ask === 'wait') Object.assign(PB.ui, { ask: 'done', answers });
    } catch (e) { PB.ui.ask = ''; PB.tell(spot, false, PB.why(e)); }
    PB.render();
  },
});
