/* Usage: the Claude limits, where tokens went, and what was read again. Everything here is from /api/usage. */
PB.usageData = () => {
  const u = PB.usage[PB.hours()];
  if (u) PB.lastUsage = u;
  return u || PB.lastUsage || null;
};

/* ---------- the limits: how far each has gone, and where it ends at this pace ---------- */
PB.pace = (limit) => {
  const now = PB.state.now, width = limit.resets - limit.from, at = (t) => Math.min(1, Math.max(0, (t - limit.from) / width));
  const part = at(now), end = part ? limit.used / part : 0, hit = end > limit.stop ? limit.stop / end : 1;
  const points = (limit.points.length ? limit.points : [[limit.from, 0]]).filter((p) => p[0] <= now).map(([t, v]) => [at(t), v]);
  if (!points.length || points[points.length - 1][0] < part) points.push([part, limit.used]);
  const read = (f) => {
    if (f > part) return Math.min(limit.stop, end * f);
    const next = points.findIndex((p) => p[0] >= f);
    if (next <= 0) return points[0][1];
    const [a, b] = [points[next - 1], points[next]];
    return a[1] + (b[1] - a[1]) * ((f - a[0]) / (b[0] - a[0] || 1));
  };
  return { ...limit, part, end, hit, points, read, time: (f) => limit.from + f * width };
};
PB.hourName = (t) => PB.clock(t).replace(':00', '');
PB.dayName = (t) => PB.DAYS[PB.local(t).getUTCDay()];
/* a moment in a limit's window, in a title ("Friday, 9 AM") or inside a sentence */
PB.limitWhen = (p, t, how) => {
  if (p.hours <= 24) return how === 'title' ? PB.clock(t) : how + ' ' + PB.clock(t);
  const hour = PB.hourName(Math.round(t / 3600) * 3600);
  return PB.dayName(t) + (how === 'title' ? ', ' : ' ' + how + ' ') + hour;
};
PB.limitWords = (p) => {
  const resets = 'It resets ' + PB.limitWhen(p, p.resets, 'at') + '.';
  if (p.reached) return `Reached at ${PB.clock(p.reached)}. ${resets.slice(0, -1)} and work carries on by itself.`;
  if (p.used >= p.stop) return 'New work has stopped. ' + resets;
  if (p.end <= p.stop) return `At this pace it ends at ${Math.round(p.end)}%. ${resets}`;
  const stops = p.stop < 100 ? 'new work stops' : 'it runs out';
  return `At this pace ${stops} ${PB.limitWhen(p, p.time(p.hit), p.hours <= 24 ? 'at' : 'around')}. ${resets}`;
};
PB.limitTicks = (p) => {
  const offset = PB.state.tz * 60, width = p.resets - p.from, x = (t) => (t - p.from) / width * 100, out = [];
  if (p.hours <= 24) {
    for (let t = Math.floor((p.from + offset) / 3600 + 1) * 3600 - offset; t < p.resets; t += 3600) out.push({ x: x(t), t: PB.hourName(t) });
    return out;
  }
  const midnight = Math.floor((p.from + offset) / 86400 + 1) * 86400 - offset;
  out.push({ x: x((p.from + midnight) / 2), t: PB.dayName(p.from).slice(0, 3) });
  for (let t = midnight + 43200; t < p.resets; t += 86400) out.push({ x: x(t), t: PB.dayName(t).slice(0, 3) });
  return out;
};
PB.limitCells = (p) => (p.hours <= 24 ? 30 : 28);
PB.cards.lim = (k) => {
  const u = PB.usageData(), limit = u && u.limits[+k[0]];
  if (!limit) return null;
  const p = PB.pace(limit), f = (+k[1] + 0.5) / PB.limitCells(p), x = Math.round(p.read(f)), past = f <= p.part, off = !past && f >= p.hit && p.stop < 100;
  const said = past ? x + '% used' : off ? 'New work has stopped' : p.reached ? 'Waiting for the reset' : 'About ' + x + '% used at this pace';
  return { t: PB.limitWhen(p, p.time(f), 'title'), s: said, f: off ? `The last ${100 - p.stop}% is kept for your own chats.` : '' };
};
PB.limits = (u) => h`<div class="ch lims" data-chart="lim">${u.limits.map((limit, i) => {
  const p = PB.pace(limit), full = !!p.reached || p.used >= 100, color = full ? 'var(--bad)' : 'var(--c1)', n = PB.limitCells(p);
  const xy = (f, v) => (f * 1000).toFixed(1) + ' ' + (100 - v).toFixed(2);
  const line = p.points.map(([f, v], k) => (k ? 'L' : 'M') + xy(f, v)).join('');
  const area = `${line}L${(p.part * 1000).toFixed(1)} 100L${(p.points[0][0] * 1000).toFixed(1)} 100Z`;
  const ahead = full ? '' : `M${xy(p.part, p.used)}L${xy(p.hit, Math.min(p.stop, p.end))}`;
  const tip = PB.tipKey('lim');
  const cells = Array.from({ length: n }, (_, k) => {
    const f = (k + 0.5) / n, say = `${PB.limitWhen(p, p.time(f), 'title')}, ${Math.round(p.read(f))}%${f > p.part ? ' at this pace' : ''}`;
    return h`<span role="button" aria-label="${say}" ${PB.mark('lim', i, k)}><i style="opacity: ${tip && +tip[0] === i && +tip[1] === k ? '1' : '0'}"></i></span>`;
  });
  return h`<div class="pc" data-key="${p.name}"><div class="mh"><span>${p.name}</span><b>${Math.round(p.used)}%</b><span class="mu">used</span></div><div class="pp"><u class="lim"><em>100%</em></u>${p.stop < 100 && h`<u class="lim dash" data-key="stop" style="top: ${100 - p.stop}%"><em>New work stops at ${p.stop}%</em></u>`}<svg viewBox="0 0 1000 100" preserveAspectRatio="none" aria-hidden="true"><path d="${area}" fill="${color}" opacity="0.14"></path><path class="pl" d="${line}" stroke="${color}"></path><path class="pl fc" d="${ahead}" stroke="${color}"></path></svg><span class="pe" data-key="now" style="left: ${p.part * 100}%; top: ${100 - p.used}%; background: ${color}"></span>${!full && h`<span class="pe eo" data-key="end" style="left: ${p.hit * 100}%; top: ${100 - Math.min(p.stop, p.end)}%"></span>`}<div class="pcs" data-key="cells">${cells}</div></div><div class="axis">${PB.limitTicks(p).map((t) => h`<span class="tk" style="left: ${t.x}%">${t.t}</span>`)}</div><p class="mu fs">${PB.limitWords(p)}</p></div>`;
})}${PB.pop('lim')}</div>`;

/* ---------- the tokens graph, by job, model or kind ---------- */
PB.MODEL_COLORS = { Haiku: 'var(--c3)', Sonnet: 'var(--c2)', Opus: 'var(--c1)' };
PB.modelNames = (u) => {
  const seen = [...new Set(u.bins.flatMap((b) => Object.keys(b.model)))], known = Object.keys(PB.MODEL_COLORS);
  return [...known.filter((n) => seen.includes(n)), ...seen.filter((n) => !known.includes(n))];
};
PB.split = (u) => {
  if (PB.ui.by === 'model') {
    const names = PB.modelNames(u), spare = ['var(--ch)', 'var(--ot)'];
    const parts = names.map((n, i) => [n, PB.MODEL_COLORS[n] || spare[i % 2], n]);
    return { parts, of: (b) => names.map((n) => b.model[n] || 0) };
  }
  if (PB.ui.by === 'kind') return { parts: [['Re-read', 'var(--c3)', 'kr'], ['New input', 'var(--c2)', 'ki'], ['Written', 'var(--c1)', 'kw']], of: (b) => b.kind };
  return { parts: PB.JOBS, of: (b) => b.job };
};
PB.usageTokens = (u) => {
  const { parts, of } = PB.split(u), bins = PB.binLabels(u.bins.map((b) => ({ ...b, v: of(b) })));
  const iso = parts.some((p) => p[2] === PB.ui.iso) ? PB.ui.iso : '';
  const ways = [['', 'By job'], ['model', 'By model'], ['kind', 'By kind']];
  const switcher = h`<div class="by" data-key="by">${PB.seg('Color the bars', ways.map(([v, t]) => [t, PB.ui.by === v, PB.act('split', v)]))}</div>`;
  const again = PB.ui.by === 'kind' && h`<button class="btn sm" data-key="rr" data-act="see" data-arg="reread">What gets re-read</button>`;
  return h`<section class="sec" data-key="tokens"><div class="sh"><h2>Tokens, ${PB.EVERY[PB.hours()]}</h2>${PB.tokenKeys(bins, parts, iso)}${again}${switcher}</div><div class="tall">${PB.tokenChart(bins, parts, iso)}</div></section>`;
};

/* ---------- first try or again, and long runs ---------- */
PB.TRIES = [['First try', 'var(--c1)', 'The first run on each ticket that merged.'], ['Later tries', 'var(--fix)', 'Runs after a check or a review said no.'], ['Stopped', 'var(--bad)', 'Every run on a ticket that never merged.']];
PB.LENGTHS = [['Under 50K', 'var(--c3)', 'var(--on3)'], ['50K to 100K', 'var(--c2)', 'var(--on2)'], ['Over 100K', 'var(--c1)', 'var(--on1)']];
const fact = (n, v) => ({ n, v, c: 'none' });
PB.cards.try = (k) => {
  const u = PB.usageData(), i = +k[0];
  if (!u) return null;
  const share = PB.whole(u.tries.map((t) => t.tokens))[i];
  return { t: PB.TRIES[i][0], s: PB.TRIES[i][2], rows: [fact('Share of writer tokens', share + '%'), fact('Tokens', PB.M(u.tries[i].tokens)), fact('Runs', u.tries[i].runs)] };
};
PB.cards.long = (k) => {
  const u = PB.usageData(), i = +k[1];
  if (!u) return null;
  const run = u.long[i], runs = PB.whole(u.long.map((x) => x.runs))[i], tokens = PB.whole(u.long.map((x) => x.tokens))[i];
  return { t: PB.LENGTHS[i][0], s: 'How long the conversation was when the run ended', rows: [fact('Runs', run.runs + ', ' + runs + '%'), fact('Tokens', PB.M(run.tokens) + ', ' + tokens + '%'), fact('Typical time', run.runs ? PB.span(run.typical * 60) : '')] };
};
PB.tries = (u) => {
  const share = PB.whole(u.tries.map((t) => t.tokens)), tip = PB.tipKey('try');
  const bar = PB.TRIES.map(([name, color], i) => share[i] > 0 && h`<i role="button" aria-label="${name}, ${share[i]}% of writer tokens" ${PB.mark('try', i)} style="width: ${share[i]}%; background: ${color}; opacity: ${tip && +tip[0] !== i ? '0.35' : '1'}"></i>`);
  const body = h`<div class="ch" data-chart="try"><p class="find"><b>${share[1] + share[2]}%</b><span>of writer tokens went to later tries and stopped tickets</span></p><div class="sb one"><div>${bar}</div></div>${PB.pop('try')}</div>`;
  return PB.section('First try or again', PB.keys(PB.TRIES.map(([t, c], i) => h`<span class="key"><i style="background: ${c}"></i><span>${t}</span> <span>${share[i]}%</span></span>`)), body);
};
PB.longRuns = (u) => {
  const rows = [['Runs', PB.whole(u.long.map((x) => x.runs))], ['Tokens', PB.whole(u.long.map((x) => x.tokens))]], tip = PB.tipKey('long'), on = tip ? +tip[1] : null;
  const bars = rows.map(([name, share], i) => h`<div class="sb"><span>${name}</span><div>${PB.LENGTHS.map(([length, color, ink], k) => share[k] > 0 && h`<i role="button" aria-label="${length}, ${share[k]}% of ${name.toLowerCase()}" ${PB.mark('long', i, k)} style="width: ${share[k]}%; background: ${color}; color: ${ink}; opacity: ${on !== null && on !== k ? '0.35' : '1'}"><b>${share[k]}%</b></i>`)}</div></div>`);
  const body = h`<div class="ch" data-chart="long"><p class="find"><b>${rows[1][1][2]}%</b><span>of lane tokens went to runs with a conversation over 100K</span></p>${bars}${PB.pop('long')}</div>`;
  return PB.section('Long runs', PB.keys(PB.LENGTHS.map(([t, c], k) => PB.key(c, t, h` style="opacity: ${on !== null && on !== k ? '0.45' : '1'}"`))), body);
};

/* ---------- the biggest chats and tickets ---------- */
PB.tableHead = (name) => h`<div class="bl bhd"><span>${name}</span><span></span><span class="r">Tokens</span></div>`;
PB.cards.chat = (k) => {
  const u = PB.usageData(), c = u && u.chats.find((x) => x.id === k[0]);
  if (!c) return null;
  return { t: c.title, s: 'Its conversation grew to ' + PB.K(c.peak), rows: [fact('Tokens', PB.M(c.tokens)), fact('Share of all chats', Math.round(100 * c.tokens / (u.chatTokens || 1)) + '%'), fact('Re-read', c.reread + '%')] };
};
PB.chats = (u) => {
  const list = u.chats.slice(0, 5), most = Math.max(1, ...list.map((c) => c.tokens));
  const rows = list.map((c) => h`<div class="bl" data-key="${c.id}"><span class="ti"><span><button class="tl0" data-act="see" data-arg="chat:${c.id}">${c.title}</button><span class="mu fs">grew to ${PB.K(c.peak)}</span></span></span><span class="bb" role="button" aria-label="${c.title}, ${PB.M(c.tokens)} tokens" ${PB.mark('chat', c.id)}><i style="width: ${100 * c.tokens / most}%; background: var(--ch)"></i></span><span class="r">${PB.M(c.tokens)}</span></div>`);
  const none = !list.length && h`<p class="none">${u.chatNote || 'No chats in this time.'}</p>`;
  return PB.section('Biggest chats', '', h`<div class="ch" data-chart="chat">${PB.tableHead('Chat')}${rows}${none}${PB.pop('chat')}</div>`);
};
PB.bigTickets = (u) => PB.section('Biggest tickets', '', h`${PB.tableHead('Ticket')}${u.big.slice(0, 5).map((t) => h`<div class="bl" data-key="${t.key}"><span class="ti"><span>${PB.link(t.key, t.title)}<span class="mu fs">${PB.showOf(t.key)}</span></span></span><span class="times">${t.times.toFixed(1)} times typical</span><span class="r">${PB.M(t.tokens)}</span></div>`)}${!u.big.length && h`<p class="none">No ticket finished in this time.</p>`}`);
PB.byModel = (u) => {
  const iso = PB.ui.iso, by = PB.ui.by;
  const dim = (m) => !iso || by === 'kind' || (by === 'model' ? iso === m.model : iso === m.who) ? '1' : '0.4';
  return PB.section('By model and job', '', h`<table><thead><tr><th>Model</th><th class="r">Runs</th><th class="r">Tokens</th></tr></thead><tbody>${u.models.map((m) => h`<tr class="mr" data-key="${m.model}-${m.job}" style="opacity: ${dim(m)}"><td><b>${m.model}</b> ${m.job}</td><td class="r">${m.runs}</td><td class="r">${PB.M(m.tokens)}</td></tr>`)}</tbody></table>`);
};
PB.bySize = (u) => PB.section('By size of change', '', h`<table><thead><tr><th>Lines changed</th><th class="r">Merged</th><th class="r">Tokens</th><th class="r">Time</th></tr></thead><tbody>${u.sizes.map((s) => h`<tr data-key="${s.label}"><td>${s.label}</td><td class="r">${s.merged}</td><td class="r">${s.merged ? PB.M1(s.tokens) : ''}</td><td class="r">${s.merged ? PB.span(s.minutes * 60) : ''}</td></tr>`)}</tbody></table><p class="note">Tokens and time are for a typical ticket.</p>`);

PB.views.usage = () => {
  const u = PB.usageData();
  const said = u ? `${PB.M(u.total)} in the last ${PB.WORDS[u.hours]}` : '';
  const top = h`<div class="top"><h1 class="g">Usage <span class="hq">${said}</span></h1>${PB.rangeControl()}</div>`;
  if (!u) return top;
  return h`${top}${u.limits.length > 0 && h`<section class="sec" data-key="limits"><div class="sh"><h2>Claude allowance</h2></div>${PB.limits(u)}</section>`}${PB.usageTokens(u)}<div class="two" data-key="tries">${PB.tries(u)}${PB.longRuns(u)}</div><div class="two" data-key="big">${PB.chats(u)}${PB.bigTickets(u)}</div><div class="two" data-key="tables">${PB.byModel(u)}${PB.bySize(u)}</div>`;
};
PB.acts.split = (by) => { PB.ui.by = by; PB.ui.iso = ''; delete PB.ui.tips.tok; PB.render(); };
