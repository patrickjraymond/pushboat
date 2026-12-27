/* The charts and the card that opens on a mark. */
PB.COLOR = { w: 'var(--c1)', f: 'var(--fix)', r: 'var(--c2)', c: 'var(--c3)', h: 'var(--hold)' };
PB.NAME = { w: 'Writing', f: 'Fixing', r: 'Review', c: 'Test', h: 'Holding' };

/* ---------- the card ---------- */
PB.mark = (...tip) => PB.raw(`data-tip="${PB.esc(tip.join('|'))}" data-key="${PB.esc(tip.join('-'))}" tabindex="0"`);
PB.tipKey = (chart) => (PB.ui.tips[chart] ? PB.ui.tips[chart].key : null);
PB.place = (chart, el) => {
  const box = el.closest('[data-chart]'), b = box.getBoundingClientRect(), r = el.getBoundingClientRect(), W = box.offsetWidth, k = b.width / W || 1;
  const rem = PB.rem(), wide = W > 31 * rem, card = 7.75 * rem, gap = 0.5 * rem; /* the card is 15.5rem wide */
  const x = (r.left + r.width / 2 - b.left) / k, y = (r.top - b.top) / k, ht = r.height / k, w = r.width / k;
  const side = (at, top, t) => ({ x: at, y: top, t });
  if ((chart === 'tok' || chart === 'hb') && wide) return x < W / 2 ? side(x + w / 2 + gap, 0, 'none') : side(x - w / 2 - gap, 0, 'translateX(-100%)');
  if (chart === 'lim' && wide) return x < W / 2 ? side(x + gap, y + gap, 'none') : side(x - gap, y + gap, 'translateX(-100%)');
  const half = Math.min(card, W / 2), mid = Math.max(half, Math.min(W - half, x));
  if (!wide && ['lim', 'chat', 'src', 'grow'].includes(chart)) return side(mid, y + ht + gap, 'translate(-50%, 0)');
  const up = y > 10.5 * rem || (!wide && chart !== 'tok' && chart !== 'hb');
  return side(mid, up ? y - gap : y + ht + gap, up ? 'translate(-50%, -100%)' : 'translate(-50%, 0)');
};
PB.show = (el, pin) => {
  const [chart, ...key] = el.dataset.tip.split('|'), cur = PB.ui.tips[chart];
  if (cur && cur.pin && !pin) return;
  PB.ui.tips[chart] = { key, pin, ...PB.place(chart, el) };
  PB.render();
};
PB.pin = (el) => {
  const [chart, ...key] = el.dataset.tip.split('|'), cur = PB.ui.tips[chart];
  if (cur && cur.pin && cur.key.join() === key.join()) return PB.drop(chart);
  PB.show(el, true);
};
PB.drop = (chart) => { delete PB.ui.tips[chart]; PB.render(); };
PB.acts.drop = (chart) => PB.drop(chart);
PB.pop = (chart) => {
  const tip = PB.ui.tips[chart], card = tip && PB.cards[chart] && PB.cards[chart](tip.key);
  if (!card) return '';
  return h`<div class="pop ${tip.pin ? 'pinned' : ''}" data-key="pop" style="left: ${tip.x}px; top: ${tip.y}px; transform: ${tip.t}"><div class="pt"><b>${card.t}</b><span class="mu">${card.num || ''}</span></div><div class="ps">${card.s}</div>${(card.rows || []).map((r) => h`<div class="pr"><i style="background: ${r.c || 'none'}"></i><span style="font-weight: ${r.w || '400'}">${r.n}</span><span class="pv" style="font-weight: ${r.w || '400'}">${r.v}</span></div>`)}<div class="pf">${card.f || ''}</div>${tip.pin && card.act && PB.btnSmall(card.act, chart)}${tip.pin && card.see && h`<button class="btn sm" data-act="see" data-arg="${card.see}">Open issue</button>`}${tip.pin && h`<button class="btn sm" data-act="drop" data-arg="${chart}">Close</button>`}</div>`;
};
PB.btnSmall = (act, chart) => h`<button class="btn sm pri" data-do="${JSON.stringify(act.do)}" data-drop="${chart}">${act.t}</button>`;

/* a finger or a pointer over a mark opens its card; over a time plot it picks the minute being read */
PB.pointing = (app) => {
  const over = (e) => {
    if (e.pointerType === 'touch') return;
    const el = e.target.closest('[data-tip]');
    if (el && !el.contains(e.relatedTarget)) PB.show(el, false);
  };
  const out = (el, to) => {
    if (!el || el.contains(to)) return;
    const chart = el.dataset.tip.split('|')[0], tip = PB.ui.tips[chart];
    if (tip && !tip.pin) PB.drop(chart);
  };
  app.addEventListener('pointerover', over);
  app.addEventListener('pointerout', (e) => {
    if (e.pointerType !== 'touch') out(e.target.closest('[data-tip]'), e.relatedTarget);
    const scrub = e.target.closest('[data-scrub]');
    if (scrub && !scrub.contains(e.relatedTarget)) PB.minute(null);
  });
  app.addEventListener('focusin', (e) => { if (e.target.matches('[data-tip]:focus-visible')) PB.show(e.target, false); });
  app.addEventListener('focusout', (e) => out(e.target.closest('[data-tip]'), e.relatedTarget));
  const scrubbed = (e) => {
    const box = e.target.closest('[data-scrub]');
    if (!box) return;
    const plot = box.querySelector('[data-plot]') || box, b = plot.getBoundingClientRect(), f = (e.clientX - b.left) / b.width;
    PB.minute(f < 0 || f > 1 ? null : Math.min(71, Math.floor(f * 72)));
  };
  app.addEventListener('pointermove', scrubbed);
  app.addEventListener('pointerdown', scrubbed);
};
PB.minute = (i) => { if (PB.ui.hov !== i) { PB.ui.hov = i; PB.render(); } };

/* ---------- time ---------- */
PB.window = () => { const now = PB.state.now, long = Math.min(PB.hours(), 24) * 3600; return { now, R: long, T0: now - long, X: (t) => (t - (now - long)) / long * 100 }; };
PB.ticks = () => {
  const { now, R, T0, X } = PB.window(), step = { 10800: 1800, 21600: 3600, 43200: 7200, 86400: 14400 }[R], offset = PB.state.tz * 60;
  const hour = Math.floor((now + offset) / 3600) * 3600 - offset, out = [];
  for (let t = hour - 86400; t < now - step * 0.3; t += step) if (t >= T0 + step * 0.2) out.push({ x: X(t), t: PB.clock(t).replace(':00', '') });
  return out;
};
/* the times under a chart. The last one is always now, at the edge, so nobody has to guess how fresh the chart is */
PB.axis = (ticks) => h`${ticks.map((t) => h`<span class="tk" data-key="${t.t}" style="left: ${t.x}%">${t.t}</span>`)}<span class="tk nw" data-key="edge">${PB.clock(PB.state.now)}</span>`;
/* the minute under the pointer, or now */
PB.moment = () => {
  const { now, R, T0 } = PB.window(), live = PB.ui.hov === null, i = live ? 71 : PB.ui.hov;
  return { live, T: live ? now : T0 + (i + 0.5) * R / 72, p: (i + 0.5) / 72 };
};

/* ---------- lanes ---------- */
/* the row of a test that holds no lane, "" for every other step: one that GitHub runs, or one of the merge line on this Mac. Another issue may work in the lane that its issue had */
PB.away = (g) => (g.k !== 'c' ? '' : !g.slot ? 'GitHub' : (g.note || '').startsWith('In the merge line') ? 'Merge line' : '');
/* which lane or check a stretch of work was in, and which ticket was where. 0 is none */
PB.laneAt = (t, T) => {
  const last = t.path.filter((g) => g.a <= T).pop(), holds = t.end === null && t.lane && last === t.path[t.path.length - 1]; /* a project without reviews */
  if (last && PB.away(last) && !holds || t.end === null && !t.lane && !PB.stepAt(t, T) && !t.path.some((g) => g.a > T)) return 0;
  const own = t.path.filter((g) => g.k !== 'c'), past = own.filter((g) => g.a <= T);
  return past.length ? past[past.length - 1].slot : own.length ? own[0].slot : t.lane;
};
PB.inLane = (L, T, live) => Object.entries(PB.state.tickets).find(([, t]) => t.start !== null && t.start <= T && (t.end === null || (!live && t.end > T)) && PB.laneAt(t, T) === L);
PB.stepAt = (t, T) => t.path.find((g) => g.a <= T && (g.b === null || g.b > T));
PB.ticketCard = (key, on) => {
  const t = PB.ticket(key);
  if (!t) return null;
  const now = PB.state.now;
  const rows = (t.path || []).map((g, i) => ({ c: PB.COLOR[g.k], n: PB.NAME[g.k], v: PB.span((g.b === null ? now : g.b) - g.a), w: i === on ? '600' : '400' }));
  return { t: t.title, num: t.show, s: t.state, rows, f: t.tokens ? PB.M1(t.tokens) + ' tokens' : '', see: key };
};
PB.cards.lanes = (k) => PB.ticketCard(k[0], +k[1]);
PB.cards.rel = (k) => PB.ticketCard(k[0], -1);
/* the ticket under the pointer in a lane or a release: the others dim */
PB.hot = () => { const k = PB.tipKey('lanes') || PB.tipKey('rel'); return k ? k[0] : null; };

PB.lanes = () => {
  const S = PB.state, { now, T0, X } = PB.window(), { live, T } = PB.moment();
  const all = Object.entries(S.tickets), inRange = (g) => g.a < now && (g.b === null ? now : g.b) > T0;
  const hot = PB.hot(), hotTicket = hot && S.tickets[hot], dim = hotTicket && (hotTicket.end === null || hotTicket.end > T0);
  const segments = all.flatMap(([key, t]) => t.path.map((g, i) => ({ key, t, g, i }))).filter((x) => inRange(x.g));
  const seg = ({ key, t, g, i, level, rows }) => {
    const x = Math.max(0, X(g.a)), w = X(g.b === null ? now : g.b) - x, label = g.k === 'w' && h`<b>${t.show.replace('#', '')}</b>`;
    const say = `${t.show}, ${PB.NAME[g.k]}, ${PB.span((g.b === null ? now : g.b) - g.a)}`;
    return h`<span class="sg ${g.b === null && g.k !== 'h' ? 'live' : ''}" role="button" aria-label="${say}" ${PB.mark('lanes', key, i)} style="left: ${x}%; width: max(2px, calc(${w}% - 2px));${level === undefined ? '' : ` top: calc(${100 * level / rows.length}% + ${level ? 2 : 0}px); bottom: ${100 - 100 * (level + 1) / rows.length}%;`} background: ${PB.COLOR[g.k]}; color: var(--on1); opacity: ${dim && key !== hot ? '0.22' : '1'}">${label}</span>`;
  };
  const lanes = Math.max(S.limit, ...segments.filter((x) => x.g.k !== 'c').map((x) => x.g.slot), ...all.filter(([, t]) => t.end === null && t.lane).map(([, t]) => t.lane));
  /* a test on this Mac is drawn in the lane of its issue, whichever place the runner gave it */
  const laneOf = (x) => (PB.away(x.g) ? 0 : x.g.k === 'c' ? PB.laneAt(x.t, x.g.a) : x.g.slot);
  /* the tests on GitHub have a row of their own, and those of the merge line on this Mac too. The ones at the same time share its height */
  const outside = (name) => {
    if (!all.some(([, t]) => t.path.some((g) => PB.away(g) === name))) return '';
    const list = segments.filter((x) => PB.away(x.g) === name).sort((a, b) => a.g.a - b.g.a), ends = [];
    list.forEach((x) => {
      const free = ends.findIndex((end) => end <= x.g.a);
      Object.assign(x, { level: free < 0 ? ends.length : free, rows: ends });
      ends[x.level] = x.g.b === null ? now : x.g.b;
    });
    const testing = list.filter((x) => x.g.a <= T && (x.g.b === null || x.g.b > T)).map((x) => x.t.show);
    return row(name, testing.length ? 'Testing ' + testing.join(', ') : 'No tests', list);
  };
  const next = S.queue.ready.map((r) => r[0]);
  const doing = (L) => {
    const found = PB.inLane(L, T, live);
    if (!found) {
      if (!live) return 'Free';
      if (L > S.limit) return 'Closed';
      if (S.paused) return 'Paused';
      if (S.hold && S.hold.holds) return 'Free';
      const n = next.shift();
      return n ? 'Next: ' + PB.showOf(n) : 'Free';
    }
    const t = found[1], g = PB.stepAt(t, T);
    return (g ? PB.NAME[g.k] : 'Waiting to be tested') + ' ' + t.show + (live && g ? ', ' + PB.span(T - g.a) : '') + (live && L > S.limit ? ', then closes' : '');
  };
  const row = (name, text, list) => h`<div class="lane" role="group" data-key="${name}" aria-label="${name}, ${text}"><span>${name}</span><div class="track">${list.map(seg)}</div></div>`;
  const range = (n) => Array.from({ length: n }, (_, i) => i + 1);
  const marks = all.filter(([, t]) => t.end !== null && t.end > T0 && (t.result === 'merged' || t.result === 'stopped')).map(([key, t]) => {
    const ok = t.result === 'merged';
    return h`<span class="mk" role="button" aria-label="${t.show} ${t.result} ${PB.clock(t.end)}" ${PB.mark('lanes', key, -1)} style="left: ${X(t.end)}%; opacity: ${dim && key !== hot ? '0.22' : '1'}">${ok ? h`<b class="dia"></b>` : h`<b class="xx">✕</b>`}</span>`;
  });
  const { p } = PB.moment();
  const ticks = PB.axis(PB.ticks());
  return h`<div class="ch lanes" data-chart="lanes" data-scrub>${range(lanes).map((L) => row('Lane ' + L, doing(L), segments.filter((x) => laneOf(x) === L)))}${outside('GitHub')}${outside('Merge line')}<div class="lane" data-key="finished"><span>Finished</span><div class="track clean" data-plot>${marks}</div></div><div class="lane ax" data-key="ax"><span></span><div class="axis">${ticks}<span class="tt" data-key="now" style="left: ${p * 100}%; opacity: ${live ? '0' : '1'}">${PB.clock(T)}</span></div></div><div class="cross" data-key="cross" style="opacity: ${live ? '0' : '1'}"></div>${PB.pop('lanes')}</div>`;
};
PB.laneKeys = () => PB.keys(h`${PB.key('var(--c1)', 'Writing')}${PB.key('var(--fix)', 'Fixing')}${PB.key('var(--c2)', 'Review')}${PB.key('var(--c3)', 'Test')}<span class="key"><b class="dia"></b>Merged</span><span class="key"><b class="xx">✕</b>Stopped</span>${PB.state.hold && PB.key('var(--hold)', 'Holding')}`);

/* ---------- this Mac: processor, memory, heat ---------- */
PB.macRow = (r) => ({ cl: r[1], cc: r[2], co: r[3], ml: r[4], mc: r[5], mo: r[6], heat: r[7], who: r[8] || {} });
PB.macModel = () => {
  const { R, T0 } = PB.window(), per = R / 72, rows = PB.state.mac.rows, moment = PB.moment();
  const zero = { cl: 0, cc: 0, co: 0, ml: 0, mc: 0, mo: 0, heat: 0, who: {} };
  const buckets = Array.from({ length: 72 }, (_, i) => {
    const a = Math.floor((T0 + i * per) / 300) * 300, b = Math.max(a + 300, Math.floor((T0 + (i + 1) * per) / 300) * 300);
    const hit = rows.filter((r) => r[0] >= a && r[0] < b).map(PB.macRow);
    if (!hit.length) return zero;
    const out = { who: hit[hit.length - 1].who };
    ['cl', 'cc', 'co', 'ml', 'mc', 'mo', 'heat'].forEach((k) => { out[k] = PB.sum(hit.map((x) => x[k])) / hit.length; });
    out.heat = Math.round(out.heat);
    return out;
  });
  const now = PB.state.mac.now ? PB.macRow(PB.state.mac.now) : zero;
  return { ...moment, buckets, at: moment.live ? now : buckets[PB.ui.hov], now };
};
PB.HEAT = { 0: '', 1: 'Cool', 2: 'Warm', 3: 'Hot' };
PB.stacks = (buckets, keys, max) => keys.map((key, k) => buckets.map((b, i) => {
  const under = PB.sum(keys.slice(0, k).map((x) => b[x])), over = under + b[key];
  const y = (v) => (84 - Math.min(1, v / max) * 84).toFixed(1);
  return `M${i * 10 + 1} ${y(under)}V${y(over)}H${i * 10 + 9}V${y(under)}Z`;
}).join(''));
PB.hist = (paths, say) => h`<svg class="hist" role="img" aria-label="${say}" viewBox="0 0 720 84" preserveAspectRatio="none">${paths.map((d, i) => h`<path class="hp" d="${d}" fill="var(${['--c1', '--c3', '--ot'][i]})"></path>`)}</svg>`;
PB.macChart = () => {
  const S = PB.state, mac = S.mac, m = PB.macModel(), at = m.at, cp = Math.round(at.cl + at.cc + at.co), used = at.ml + at.mc + at.mo;
  const gb = (x) => x.toFixed(1) + ' GB', xl = h`<span class="xl" style="opacity: ${m.live ? '0' : '1'}"></span>`;
  const axis = h`<div class="axis">${PB.axis(PB.ticks().filter((t, i, all) => i % 2 === (all.length > 5 ? 0 : 1)))}</div>`;
  const val = (color, name, v) => h`<div><i style="background: ${color}"></i><span>${name}</span><b>${v}</b></div>`;
  const col = (title, big, unit, plot, vals) => h`<div class="mc" data-scrub><div class="mh"><span>${title}</span><b>${big}</b><span class="mu">${unit}</span></div>${plot}<div class="vals">${vals}</div></div>`;
  const high = m.live ? mac.pressure === 'high' : used > mac.memory * 0.875, level = Math.round(at.heat);
  const inRange = mac.rows.filter((r) => r[0] >= PB.window().T0);
  const spent = (l) => { const n = inRange.filter((r) => r[7] === l).length * 300; return n ? PB.span(n) : '0 min'; };
  const cores = h`<div class="cores"><div role="img" aria-label="Load on each of the ${mac.cores} cores">${mac.each.map((x) => h`<span class="co"><i style="height: ${Math.max(6, Math.min(100, Math.round(x)))}%"></i></span>`)}</div><span>Cores</span></div>`;
  const processor = col('Processor', cp + '%', `of ${mac.cores} cores`,
    h`<div class="prow"><div class="plot" data-plot><u class="lim"><em>100%</em></u>${PB.hist(PB.stacks(m.buckets, ['cl', 'cc', 'co'], 100), 'Processor use over time')}${xl}${axis}</div>${mac.each.length > 0 && cores}</div>`,
    h`${val('var(--c1)', 'Lanes', Math.round(at.cl) + '%')}${val('var(--c3)', 'Tests', Math.round(at.cc) + '%')}${val('var(--ot)', 'Everything else', Math.round(at.co) + '%')}${val('none', 'Load per core', m.live ? mac.load.toFixed(1) : '–')}`);
  const memory = col('Memory', gb(used), `of ${mac.memory} GB, ${high ? 'pressure high' : 'pressure fine'}`,
    h`<div class="plot" data-plot><u class="lim dash"><em>High above ${Math.round(mac.memory * 0.875)} GB</em></u>${PB.hist(PB.stacks(m.buckets, ['ml', 'mc', 'mo'], mac.memory), 'Memory use over time')}${xl}${axis}</div>`,
    h`${val('var(--c1)', 'Lanes', gb(at.ml))}${val('var(--c3)', 'Tests', gb(at.mc))}${val('var(--ot)', 'Everything else', gb(at.mo))}${val('var(--todo)', 'Free', gb(Math.max(0, mac.memory - used)))}`);
  const heat = col('Heat', PB.HEAT[level], mac.fan ? 'fan in this Mac' : 'no fan in this Mac',
    h`<div class="plot" data-plot><u class="lim"><em>Hot</em></u><div class="heat" role="img" aria-label="Heat over time">${m.buckets.map((b) => h`<i style="background: var(--h${b.heat || 1}); height: ${[0, 33.3, 66.6, 100][b.heat]}%"></i>`)}</div>${xl}${axis}</div>`,
    h`${val('var(--h1)', 'Cool', spent(1))}${val('var(--h2)', 'Warm', spent(2))}${val('var(--h3)', 'Hot', spent(3))}`);
  return h`<div class="mac">${processor}${memory}${heat}</div>`;
};
PB.macKeys = () => { const m = PB.moment(); return h`<span class="mu">${m.live ? 'now' : 'at ' + PB.clock(m.T)}</span>${PB.keys([PB.key('var(--c1)', 'Lanes'), PB.key('var(--c3)', 'Tests'), PB.key('var(--ot)', 'Everything else')])}`; };

/* ---------- disks ---------- */
PB.DISK = [['Lane folders', 'var(--c1)'], ['Build files', 'var(--c2)'], ['Everything else', 'var(--c3)']];
PB.size = (gb) => (gb >= 1000 ? +(gb / 1000).toFixed(2) + ' TB' : Math.round(gb) + ' GB');
PB.cards.disk = (k) => {
  const d = PB.state.disks[+k[0]];
  if (!d) return null;
  return { t: d.name, s: PB.size(d.free) + ' free', rows: PB.DISK.map(([n, c], i) => ({ n, c, v: PB.size(d.parts[i]) })), f: `New work stops after ${PB.size(Math.max(0, d.free - d.floor))} more` };
};
PB.disks = () => h`<div class="ch disks" data-chart="disk">${PB.state.disks.map((d, i) => h`<div class="dsk"><div class="dh"><span>${d.name}</span><b class="end">${PB.size(d.free)}</b><span class="mu">free of ${PB.size(d.total)}</span></div><div class="db" role="button" aria-label="${d.name}, ${PB.size(d.free)} free of ${PB.size(d.total)}" ${PB.mark('disk', i)}>${d.parts.map((x, k) => h`<i style="width: ${x / d.total * 100}%; background: ${PB.DISK[k][1]}"></i>`)}<u style="left: ${(1 - d.floor / d.total) * 100}%"></u></div></div>`)}${PB.pop('disk')}</div>`;
PB.diskKeys = () => PB.keys([...PB.DISK.map(([n, c]) => PB.key(c, n)), h`<span class="key"><b class="bar"></b>New work stops</span>`]);

/* ---------- releases ---------- */
PB.CELL = { m: 'var(--done)', w: 'var(--inl)', q: 'none', o: 'var(--todo)', s: 'var(--bad)' };
PB.releases = () => {
  const hot = PB.hot(), order = 'mwqso';
  return h`<div class="ch" data-chart="rel">${PB.state.releases.map((r) => {
    const cells = r.cells.slice().sort((a, b) => order.indexOf(a[1]) - order.indexOf(b[1])), merged = cells.filter((c) => c[1] === 'm').length;
    return h`<div class="rel" data-key="${r.name}"><div class="relh"><b>${r.name}</b><span class="mu">${merged} of ${cells.length} merged</span><span class="mu">${r.tokens < 1e6 ? PB.M(r.tokens) : PB.M(Math.round(r.tokens / 1e6) * 1e6).replace('.0M', 'M')} tokens</span><b class="end">${cells.length ? Math.round(100 * merged / cells.length) : 0}%</b></div><div class="cells">${cells.map(([key, k]) => h`<span class="ce ${k === 'q' ? 'cq ' : k === 's' ? 'cx ' : ''}${hot === key ? 'hot' : ''}" role="button" aria-label="${PB.showOf(key)} ${PB.titleOf(key)}" ${PB.mark('rel', key)} style="background: ${PB.CELL[k]}"></span>`)}</div></div>`;
  })}${PB.pop('rel')}</div>`;
};
PB.releaseKeys = () => PB.keys(h`${PB.key('var(--done)', 'Merged')}${PB.key('var(--inl)', 'In a lane')}<span class="key"><i class="cq"></i>Needs you</span>${PB.key('var(--bad)', 'Stopped')}${PB.key('var(--todo)', 'Not started')}`);

/* ---------- stacked bars over time: tokens and finished tickets ---------- */
/* how the bars of a range are labelled: every nth one, and the last day by name */
PB.binLabels = (bins) => {
  const r = PB.hours(), every = r === 720 ? 5 : r === 168 ? 1 : r < 12 ? 3 : 2;
  return bins.map((b, i) => {
    const today = r > 24 && i === bins.length - 1;
    const date = () => (PB.dayNumber(b.a) === PB.dayNumber(PB.state.now) || today ? 'Today' : PB.date(b.a));
    const time = () => PB.clock(b.a).replace(':00', '').replace(/:\d\d/, r > 6 ? '' : '$&');
    const label = r > 24 ? date() : time();
    return { ...b, label: (r > 24 ? (bins.length - 1 - i) % every : i % every) ? '' : label, full: r > 24 ? (today ? 'Last 24 hours' : date()) : PB.clock(b.a) + ' to ' + PB.clock(b.b), align: today ? 'flex-end' : 'flex-start' };
  });
};
/* twelve equal pieces of a range of a day or less */
PB.twelve = () => { const { now, R } = PB.window(); return Array.from({ length: 12 }, (_, i) => ({ a: now - R + i * R / 12, b: i === 11 ? now + 1 : now - R + (i + 1) * R / 12 })); };
PB.EVERY = { 3: 'every 15 minutes', 6: 'every half hour', 12: 'by hour', 24: 'every 2 hours', 168: 'by day', 720: 'by day' };
PB.bars = (chart, bins, spans, top) => {
  const tip = PB.tipKey(chart);
  return h`<div class="ch tok" data-chart="${chart}">${top !== undefined && h`<u class="lim" data-key="lim"><em>${top}</em></u>`}${bins.map((b, i) => h`<div class="tb" data-key="${i}" role="button" aria-label="${spans(b).say}" data-tip="${chart}|${i}" tabindex="0" style="opacity: ${tip && +tip[0] !== i ? '0.35' : '1'}"><div class="tc">${spans(b).parts.map(([share, color]) => h`<span style="height: ${share}%; background: ${color}"></span>`)}</div><span class="tl" style="justify-content: ${b.align}">${b.label}</span></div>`)}${PB.pop(chart)}</div>`;
};
/* parts: [name, color, id]; each bin has .v, one number for each part */
PB.tokenBins = [];
PB.tokenChart = (bins, parts, iso) => {
  const at = parts.findIndex((p) => p[2] === iso), value = (b) => (at < 0 ? PB.sum(b.v) : b.v[at]);
  const top = Math.max(0, ...bins.map(value));
  PB.tokenBins = bins.map((b) => ({ ...b, parts, at }));
  return PB.bars('tok', bins, (b) => ({
    say: `${b.full}, ${PB.M1(PB.sum(b.v))} tokens`,
    parts: parts.map((p, i) => [!top || (at >= 0 && at !== i) ? 0 : b.v[i] / top * 100, p[1]]),
  }), PB.M(top));
};
PB.cards.tok = (k) => {
  const b = PB.tokenBins[+k[0]];
  if (!b) return null;
  return { t: b.full, s: PB.M1(PB.sum(b.v)) + ' tokens', rows: b.parts.map((p, i) => ({ n: p[0], c: p[1], v: PB.M1(b.v[i]), w: b.at === i ? '600' : '400' })), f: b.parts[0][0] === 'Re-read' ? 'Re-read is the conversation so far, sent again at every step.' : '' };
};
/* the legend of the token graph, which picks one part out */
PB.tokenKeys = (bins, parts, iso) => {
  const share = PB.whole(parts.map((_, i) => PB.sum(bins.map((b) => b.v[i]))));
  return PB.keys(parts.map((p, i) => h`<button class="key kb" data-key="${p[0]}" aria-pressed="${String(iso === p[2])}" data-act="iso" data-arg="${p[2]}" style="opacity: ${iso && iso !== p[2] ? '0.45' : '1'}"><i style="background: ${p[1]}"></i><span>${p[0]}</span> <span>${share[i]}%</span></button>`));
};
PB.acts.iso = (id) => { PB.ui.iso = PB.ui.iso === id ? '' : id; delete PB.ui.tips.tok; PB.render(); };

/* ---------- backlog ---------- */
PB.BACKLOG = [['Started', 'var(--c1)'], ['Ready', 'var(--c2)'], ['Backlog', 'var(--c3)'], ['Not sorted', 'var(--ot)']];
PB.cards.bk = (k) => {
  const b = PB.state.backlog[+k[0]];
  if (!b) return null;
  return { t: b.name, s: PB.plural(PB.sum(b.n), 'ticket', 'tickets'), rows: PB.BACKLOG.map(([n, c], i) => ({ n, c, v: b.n[i], w: i === +k[1] ? '600' : '400' })) };
};
PB.backlog = () => {
  const list = PB.state.backlog, max = Math.max(1, ...list.map((b) => PB.sum(b.n))), tip = PB.tipKey('bk'), on = tip ? +tip[1] : null;
  if (!list.length) return h`<p class="none">The backlog is empty.</p>`;
  return h`<div class="ch" data-chart="bk">${list.map((b, bi) => h`<div class="bk" data-key="${b.name}"><span>${b.name}</span><span class="bt">${PB.BACKLOG.map(([name, color], k) => b.n[k] > 0 && h`<i role="button" aria-label="${b.name}, ${name}, ${b.n[k]}" ${PB.mark('bk', bi, k)} style="width: ${b.n[k] / max * 100}%; background: ${color}; opacity: ${on !== null && on !== k ? '0.25' : '1'}"></i>`)}</span><span class="r">${on === null ? PB.sum(b.n) : b.n[on]}</span></div>`)}${PB.pop('bk')}</div>`;
};
PB.backlogKeys = () => { const tip = PB.tipKey('bk'); return PB.keys(PB.BACKLOG.map(([t, c], k) => PB.key(c, t, h` style="opacity: ${tip && +tip[1] !== k ? '0.45' : '1'}"`))); };

/* ---------- release builds ---------- */
PB.STEP = { yes: ['yes', '✓'], no: ['no', '✕'], off: ['off', ''], run: ['run live', '•'] };
PB.cards.bld = (k) => {
  const build = PB.state.builds[+k[0]], step = build && build.steps[+k[1]];
  if (!step) return null;
  const said = { yes: 'Passed in ' + step.took, no: 'Failed after ' + step.took, off: 'Not started', run: 'Running' }[step.k];
  return { t: step.t, s: said, f: step.note || '', act: step.do && { t: 'Run it again', do: step.do } };
};
PB.builds = () => h`<div class="ch" data-chart="bld">${PB.state.builds.map((b, bi) => h`<div class="bld" data-key="${b.name}"><div class="bh"><b>${b.name}</b><span class="mu">${b.when}</span><span>${b.words}</span></div><div class="stp">${b.steps.map((p, i) => h`<button class="sp ${PB.STEP[p.k][0]}" ${PB.mark('bld', bi, i)}>${PB.STEP[p.k][1] && h`<i>${PB.STEP[p.k][1]}</i> `}${p.t}</button>`)}</div></div>`)}${PB.pop('bld')}</div>`;
