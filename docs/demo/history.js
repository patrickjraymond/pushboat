/* History: how many tickets finished over time, and each one of them. */
PB.finished = () => {
  const since = PB.state.now - PB.hours() * 3600;
  const rows = PB.hours() > 24 ? (PB.history[PB.hours() / 24] || { tickets: [] }).tickets
    : Object.entries(PB.state.tickets).map(([key, t]) => ({ key, ...t }));
  return rows.filter((t) => t.end !== null && t.end >= since && (t.result === 'merged' || t.result === 'stopped')).sort((a, b) => b.end - a.end);
};
PB.historyBins = () => {
  if (PB.hours() > 24) {
    const days = (PB.history[PB.hours() / 24] || { days: [] }).days.slice().sort((a, b) => a.at - b.at);
    return PB.binLabels(days.map((d) => ({ a: d.at, b: d.at + 86400, merged: d.merged, stopped: d.stopped, typical: d.typical })));
  }
  const done = PB.finished();
  return PB.binLabels(PB.twelve()).map((b) => {
    const hit = done.filter((t) => t.end >= b.a && t.end < b.b), ok = hit.filter((t) => t.result === 'merged');
    return { ...b, merged: ok.length, stopped: hit.length - ok.length, typical: Math.round(PB.mid(ok.map((t) => t.end - t.start - (t.waited || 0))) / 60) };
  });
};
PB.cards.hb = (k) => {
  const b = PB.historyBins()[+k[0]];
  if (!b) return null;
  return { t: b.full, s: b.typical ? 'A typical issue took ' + PB.span(b.typical * 60) : 'Nothing finished', rows: [{ n: 'Merged', v: b.merged, c: 'var(--c1)' }, { n: 'Stopped', v: b.stopped, c: 'var(--bad)' }] };
};
PB.historyRows = (done) => {
  const find = PB.ui.find.trim().toLowerCase().replace('#', ''), res = PB.ui.res;
  const wanted = { all: () => true, merged: (t) => t.result === 'merged', stopped: (t) => t.result !== 'merged', fixed: (t) => t.fixes > 0 }[res];
  return done.filter((t) => wanted(t) && (!find || t.title.toLowerCase().includes(find) || t.show.toLowerCase().includes(find)));
};
PB.historyTable = () => {
  const hit = PB.historyRows(PB.finished()), shown = hit.slice(0, 20), now = PB.state.now;
  const longest = Math.max(1, ...shown.map((t) => t.end - t.start));
  const rows = shown.map((t) => {
    const ok = t.result === 'merged';
    return h`<tr data-key="${t.key}"><td class="ti"><div>${PB.link(t.key, t.title)}<span class="mu fs">${t.show}</span></div></td><td>${ok ? h`<span class="stat"><b>✓</b>Merged</span>` : h`<span class="stat no"><b>✕</b>Stopped</span>`}</td><td><span class="mini">${t.path.map((g) => h`<i style="width: ${100 * ((g.b === null ? now : g.b) - g.a) / longest}%; background: ${PB.COLOR[g.k]}"></i>`)}</span></td><td class="r">${PB.span(t.end - t.start)}</td><td class="r hid">${t.fixes || ''}</td><td class="r hid">${t.lines}</td><td class="r hid">${PB.M1(t.tokens)}</td><td class="r mu hid">${now - t.end > 86400 ? PB.date(t.end) : PB.clock(t.end)}</td></tr>`;
  });
  const foot = !hit.length ? 'No issue matches.' : hit.length > 20 || PB.hours() > 24 ? `The latest ${Math.min(20, hit.length)} are shown.` : '';
  return h`<div class="hist-t" data-key="tickets"><table><thead><tr><th>Issue</th><th>Result</th><th>Start to finish</th><th class="r"></th><th class="r hid">Fixes</th><th class="r hid">Lines</th><th class="r hid">Tokens</th><th class="r hid">Finished</th></tr></thead><tbody>${rows}</tbody></table></div><p class="note" data-key="foot">${foot}</p>`;
};
/* how well it runs by itself, from the last 20 merges whatever the chosen time */
PB.alone = () => {
  const last = PB.state.last || { merged: 0 };
  if (!last.merged) return '';
  const of = last.merged === 1 ? 'the last merge' : `of the last ${last.merged} merges`, figs = [
    ['Merged with no help', last.alone, of],
    ['Questions to you', last.asked, `for the last ${last.merged === 1 ? 'merge' : last.merged + ' merges'}`],
    ['Broke something', last.broke, 'as you marked them'],
  ];
  return h`<div class="figs three" data-key="alone">${figs.map(([label, value, under]) => h`<div class="fg"><div class="mu">${label}</div><div class="fv">${PB.roll(value)}</div><div class="mu fs">${under}</div></div>`)}</div>`;
};
PB.views.history = () => {
  const ui = PB.ui, bins = PB.historyBins(), max = Math.max(1, ...bins.map((b) => b.merged + b.stopped)), tickets = ui.ht === 'tickets';
  const merged = PB.sum(bins.map((b) => b.merged)), stopped = PB.sum(bins.map((b) => b.stopped));
  const read = PB.hours() <= 24 || !!PB.history[PB.hours() / 24];
  if (!read) return h`<div class="top"><h1 class="g">History</h1><div class="top-c">${PB.rangeControl()}${PB.refreshButton()}</div></div>${PB.bones([[`Finished issues, ${PB.EVERY[PB.hours()]}`, 'chart'], ['', 'lines']])}`;
  const chart = PB.bars('hb', bins, (b) => ({ say: `${b.full}, ${b.merged} merged, ${b.stopped} stopped`, parts: [[100 * b.stopped / max, 'var(--bad)'], [100 * b.merged / max, 'var(--c1)']] }));
  const choice = [['all', 'All results'], ['merged', 'Merged'], ['stopped', 'Stopped'], ['fixed', 'Needed fixing']];
  const filters = tickets && h`<label data-key="res"><select aria-label="Result" data-change="result" data-value="${ui.res}">${choice.map(([v, t]) => h`<option value="${v}">${t}</option>`)}</select></label><label data-key="find" class="find-in"><input type="text" aria-label="Search issues" placeholder="Search titles or numbers" value="${ui.find}" data-input="find"></label>`;
  const tools = h`<div class="tools">${PB.seg('Show', [['Issues', tickets, PB.act('shown', 'tickets')], ['Every step', !tickets, PB.act('shown', 'steps')]])}${filters}<button class="btn end" data-key="save" data-act="save">${ui.saved ? 'Saved to Downloads' : 'Save as spreadsheet'}</button></div>`;
  const steps = PB.state.events.filter((e) => e[0] >= PB.state.now - PB.hours() * 3600).slice(0, 26);
  return h`<div class="top"><h1 class="g">History <span class="hq">${`${merged} merged, ${stopped} stopped in the last ${PB.WORDS[PB.hours()]}`}</span></h1><div class="top-c">${PB.rangeControl()}${PB.refreshButton()}</div></div><section class="sec"><div class="sh"><h2>Finished issues, ${PB.EVERY[PB.hours()]}</h2>${PB.keys([PB.key('var(--c1)', 'Merged'), PB.key('var(--bad)', 'Stopped')])}</div>${chart}</section>${PB.alone()}<section class="sec">${tools}${tickets ? PB.historyTable() : PB.events(steps)}</section>`;
};
Object.assign(PB.acts, {
  shown: (which) => { PB.ui.ht = which; PB.render(); },
  result: (value) => { PB.ui.res = value; PB.render(); },
  find: (value) => { PB.ui.find = value; PB.render(); },
  save: async () => {
    const spot = PB.spot(PB.pressed);
    try { await PB.download(); PB.ui.saved = true; PB.render(); } catch (e) { PB.tell(spot, false, e.message); }
  },
});
