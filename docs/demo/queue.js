/* Queue: what starts next, what waits and why, what is parked, and the backlog. */
PB.queueLine = () => {
  const S = PB.state, free = S.limit - S.running, ready = S.queue.ready.length;
  if (S.paused) return 'Nothing starts until you resume.';
  if (S.hold) return S.hold.holds ? 'Nothing starts while the lanes hold.' : S.hold.words;
  if (free > 0 && ready) return 'A lane is free, so the first one starts within a minute.';
  return ready ? 'The first one starts in the next free lane.' : 'Nothing can start right now.';
};
/* the second line under a ticket in the line: its number, release, priority and how long it has been ready */
PB.readyLine = (key, since) => {
  const t = PB.ticket(key) || {}, release = PB.releaseName(t.release);
  const facts = [PB.showOf(key), release && (release !== t.release ? 'version ' + release : release), t.priority && t.priority + ' priority'].filter(Boolean);
  return facts.join(', ') + '.' + (since ? ' Ready since ' + PB.since(since) : '');
};
PB.parkButton = (key) => { const park = PB.actFor(key, 'park'); return park && h`<button class="qt" data-do="${JSON.stringify(park.do)}">Park</button>`; };

PB.views.queue = () => {
  const { ready, waiting, parked } = PB.state.queue;
  const next = ready.map(([key, since], i) => {
    const first = PB.actFor(key, 'first');
    return h`<div class="ln q qn ${PB.ui.tint === key ? 'tint' : ''}" data-key="${key}"><span class="mu nu">${i + 1}</span><span class="g">${PB.link(key)}<span class="fs">${PB.readyLine(key, since)}</span></span>${i > 0 && first && h`<button class="btn sm" data-do="${JSON.stringify(first.do)}">Start next</button>`}${PB.parkButton(key)}</div>`;
  });
  const row = ([key, why], last) => h`<div class="ln q" data-key="${key}"><span class="g">${PB.link(key)}<span class="fs">${PB.showOf(key)}</span></span><span class="rt">${why}</span>${last}</div>`;
  const start = (key) => { const back = PB.actFor(key, 'back'); return back && h`<button class="btn sm pk" data-do="${JSON.stringify(back.do)}">Start it</button>`; };
  const none = (words) => h`<p class="none" data-key="none">${words}</p>`;
  return h`<div class="top"><h1 class="g">Queue <span class="hq">${PB.queueLine()}</span></h1>${PB.pauseButton()}</div>${PB.section('Starts next', '', next.length ? next : none('No ticket can start right now.'))}${PB.section('Waiting', '', waiting.length ? waiting.map((r) => row(r, PB.parkButton(r[0]))) : none('Nothing is waiting.'))}${PB.section('Parked', '', parked.length ? parked.map((r) => row(r, start(r[0]))) : none('Nothing is parked.'))}${PB.section('Backlog', PB.backlogKeys(), PB.backlog())}`;
};
