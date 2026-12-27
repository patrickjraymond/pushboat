/* Choosing what to start: the first page of a new install, and the same list on Queue. S.open is every issue that nobody
marked ready: {key, show, title, release, url, priority, stop: why an agent cannot do it yet, after: what it waits for}. */
PB.copy = async (words) => {
  const spot = PB.spot(PB.pressed);
  try { await navigator.clipboard.writeText(words); } catch (e) { return PB.tell(spot, false, 'The browser did not let the page copy.'); }
  PB.ui.copied = words;
  PB.render();
  setTimeout(() => { if (PB.ui.copied === words) { PB.ui.copied = ''; PB.render(); } }, 3000);
};
PB.promptFor = (name) => (name === 'first' && PB.state && PB.state.settings.tracker === 'linear' ? PB.PROMPTS.firstLinear.replace('{team}', PB.state.settings.linear.team || '') : PB.PROMPTS[name]);
PB.copyPrompt = (name, main) => h`<button class="btn${main ? ' pri' : ''}" data-key="prompt-${name}" data-act="prompt" data-arg="${name}">${PB.ui.copied === PB.promptFor(name) ? 'Copied' : 'Copy the prompt'}</button>`;

PB.picker = (first) => {
  const S = PB.state, ui = PB.ui, linear = S.settings.tracker === 'linear', from = linear ? `the Linear team ${S.settings.linear.team || ''}` : `${S.repo} on GitHub`;
  if (!S.open.length && first) return PB.card('pick', 'Make your first issues', h`<div class="empty"><p><b>There are no open issues in ${from}.</b></p><p>Paste this prompt into Claude Code or your coding agent, in the folder of your project. It asks what you want to improve and writes your first issues. They appear here by themselves.</p><div class="kr mid">${PB.copyPrompt('first', true)}</div></div>`);
  if (!S.open.length) return PB.card('pick', 'Open issues', h`<p class="none">There are no other open issues in ${from}.</p>`);
  const kind = linear ? 'Release' : 'Milestone', names = [...new Set(S.open.map((t) => t.release).filter(Boolean))].sort((a, b) => a.localeCompare(b, 'en', { numeric: true }));
  const chosen = ui.release && (ui.release === '-' || names.includes(ui.release.slice(1))) ? ui.release : '';
  const seen = S.open.filter((t) => (!chosen || (chosen === '-' ? !t.release : t.release === chosen.slice(1))) && (t.title + ' ' + t.show).toLowerCase().includes(ui.look.toLowerCase()));
  const picked = S.open.filter((t) => ui.picked[t.key] && !t.stop), n = picked.length, free = Math.max(0, S.limit - S.running - S.queue.ready.length), over = n - free;
  const which = names.length > 0 && h`<label data-key="release">${PB.options('release', chosen, [['', 'All open issues'], ...names.map((r) => ['=' + r, `${kind} ${r}`]), ...(S.open.some((t) => !t.release) ? [['-', `No ${kind.toLowerCase()}`]] : [])], 'Which issues')}</label>`;
  const rows = seen.slice(0, ui.more ? 300 : 12).map((t) => h`<label class="ln q pk-row" data-key="${t.key}"><input class="ck" type="checkbox" value="${t.key}" data-change="picked"${ui.picked[t.key] && !t.stop ? PB.raw(' checked') : ''}${t.stop ? PB.raw(' disabled') : ''}><span class="g"><b>${t.title}</b><span class="fs">${[t.show, t.priority && t.priority.toLowerCase() + ' priority', t.after.length > 0 && 'waits for ' + t.after.join(', ')].filter(Boolean).join(', ')}</span></span>${t.stop && h`<span class="rt">${t.stop}</span>`}</label>`);
  const more = seen.length > 12 && !ui.more && h`<button class="lk" data-key="more" data-act="more">Show all ${seen.length}</button>`;
  const start = n ? h`<button class="btn pri" data-key="start" data-do="${JSON.stringify({ ready: picked.map((t) => t.key) })}">Start ${PB.plural(n, 'issue', 'issues')}</button>` : h`<button class="btn pri" data-key="none" disabled>Start</button>`;
  const said = !n ? 'Choose one or more.' : n > 50 ? 'Choose 50 or fewer at a time.' : over > 0 ? `${over === n ? (n === 1 ? 'It waits' : 'They wait') : PB.plural(over, 'waits', 'wait')} in the queue until a lane is free.` : '';
  return PB.card('pick', first ? 'Choose what to start' : 'Open issues', h`<div class="tools">${which}<label class="find-in" data-key="look"><input type="text" aria-label="Find an issue" placeholder="Find an issue" value="${ui.look}" data-input="look"></label></div><div class="rows">${rows}${!seen.length && h`<p class="none">No issue matches.</p>`}${more}</div><footer class="sf go" data-key="go">${start}<p class="mu" role="status">${said}</p></footer>`);
};
PB.startPage = () => h`<div class="top"><h1 class="g">Ready. <span class="hq">${PB.state.open.length ? 'Choose' : 'Make'} your first issues.</span></h1></div>${PB.standing()}${PB.card('how', '', PB.raw('<how-it-works></how-it-works>'))}${PB.picker(true)}${PB.state.open.length > 0 && PB.card('order', '', PB.line('Is your list not ready?', 'The prompt asks Claude or your coding agent to sort your issues, split the big ones and add what is missing.', PB.copyPrompt('list')))}`;

Object.assign(PB.acts, {
  picked: (on, el) => { PB.ui.picked = { ...PB.ui.picked, [el.value]: on }; PB.render(); },
  release: (value) => { PB.ui.release = value; PB.render(); },
  look: (words) => { PB.ui.look = words; PB.render(); },
  more: () => { PB.ui.more = true; PB.render(); },
  prompt: (name) => PB.copy(PB.promptFor(name)),
  'copy-words': (words) => PB.copy(words),
  sure: (key) => { PB.ui.sure = key; PB.render(); },
});
