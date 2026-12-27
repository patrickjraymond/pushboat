/* This Mac: the three readings large, what uses them, the drives and the checkup. */
PB.GLYPH = { yes: '✓', warn: '!', no: '✕', mu: '○' };

/* who holds the processor and the memory at the minute being read */
PB.users = () => {
  const S = PB.state, { T, live, at } = PB.macModel(), busy = [];
  const row = (name, doing, color, cpu, mem) => ({ name, doing, color, cpu, mem });
  for (let L = 1; L <= S.limit + 8; L++) {
    const found = PB.inLane(L, T, live), seen = at.who['Lane ' + L];
    if (!found && !seen) continue;
    const step = found && PB.stepAt(found[1], T);
    const doing = !found ? '' : (step ? PB.NAME[step.k] : 'Test') + ' ' + found[1].show;
    const [cpu, mem] = seen || [0, 0];
    busy.push(row('Lane ' + L, doing, 'var(--c1)', cpu, mem));
  }
  const checking = [];
  for (let m = 1; m <= S.checks; m++) {
    const found = Object.values(S.tickets).find((t) => t.path.some((g) => g.k === 'c' && g.slot === m && g.a <= T && (g.b === null || g.b > T)));
    if (found) checking.push({ m, found });
  }
  checking.forEach(({ m, found }) => {
    const [cpu, mem] = at.who['Check ' + m] || [at.cc / checking.length, at.mc / checking.length];
    busy.push(row('Test ' + m, 'Testing ' + found.show, 'var(--c3)', cpu, mem));
  });
  busy.push(row('Everything else', 'Your apps and macOS', 'var(--ot)', at.co, at.mo));
  return busy;
};
PB.users_table = () => {
  const total = PB.state.mac.memory, bar = (share, color) => h`<span class="trk"><i class="hbar" style="width: ${Math.min(100, share)}%; background: ${color}"></i></span>`;
  return h`<table class="who"><thead><tr><th>Name</th><th>Doing</th><th class="w2 dkt">Processor</th><th class="r"><span class="ph">Processor</span></th><th class="w4 dkt">Memory</th><th class="r"><span class="ph">Memory</span></th></tr></thead><tbody>${PB.users().map((u) => h`<tr data-key="${u.name}"><td><b>${u.name}</b></td><td class="ti">${u.doing}</td><td class="dkt">${bar(u.cpu, u.color)}</td><td class="r">${Math.round(u.cpu)}%</td><td class="w4 dkt">${bar(100 * u.mem / total, u.color)}</td><td class="r">${u.mem.toFixed(1)} GB</td></tr>`)}</tbody></table>`;
};

/* one line of a checkup or of a list of what is connected */
PB.status = (c, button) => h`<div class="set" data-key="${c.head}"><span class="stat hs ${c.k}"><b>${PB.GLYPH[c.k]}</b>${c.w}</span><div class="g"><b>${c.head}</b><span class="mu fs">${c.text}</span></div>${button}</div>`;
PB.fixButton = (c) => c.fix && c.do && h`<button class="btn cd" data-do="${JSON.stringify(c.do)}">${c.fix}</button>`;

PB.views.mac = () => {
  const mac = PB.state.mac, part = (name, title, keys, body) => h`<section class="sec" data-key="${name}"><div class="sh"><h2>${title}</h2>${keys}</div>${body}</section>`;
  const now = h`<span class="mu">${PB.moment().live ? 'now' : 'at ' + PB.clock(PB.moment().T)}</span>`;
  return h`<div class="top"><h1 class="g">This Mac <span class="hq">${mac.cores} cores, ${mac.memory} GB of memory, ${mac.fan ? 'with a fan' : 'no fan'}</span></h1><div class="top-c">${PB.rangeControl()}${PB.refreshButton()}</div></div>${part('read', 'Processor, memory and heat', PB.macKeys(), h`<div class="big">${PB.macChart()}</div>`)}${part('who', 'What uses it', now, PB.users_table())}${part('disk', 'Disk space', PB.diskKeys(), PB.disks())}${part('checkup', 'Checkup', '', PB.state.health.map((c) => PB.status(c, PB.fixButton(c))))}`;
};
