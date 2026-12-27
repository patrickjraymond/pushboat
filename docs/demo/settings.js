/* Settings: five short sections. Each control sends the one setting it changes. */
PB.SECTIONS = [['general', 'General'], ['project', 'Project'], ['issues', 'Issues'], ['work', 'Work'], ['agents', 'Agents'], ['connect', 'Connections']];
PB.line = (head, text, control, key) => h`<div class="set" data-key="${key || head}"><div class="g"><b>${head}</b><span class="mu fs">${text}</span></div>${control}</div>`;
PB.options = (name, value, choices, label) => h`<select aria-label="${label}" data-change="${name}" data-value="${value}">${choices.map(([v, t]) => h`<option value="${v}">${t}</option>`)}</select>`;
PB.toggle = (name, on, label) => h`<input class="sw" type="checkbox" aria-label="${label}" data-change="${name}"${on ? PB.raw(' checked') : ''}>`;
PB.stepper = (name, value, one) => h`<div class="stepr"><button class="btn" aria-label="One ${one} fewer" data-act="${name}" data-arg="-1">−</button><b>${value}</b><button class="btn" aria-label="One ${one} more" data-act="${name}" data-arg="1">+</button></div>`;

/* the version that runs, the newest one, and the switch for the look at it each day */
PB.settingsVersion = (s) => {
  const { version, at, newer, command } = PB.state.newest;
  const text = newer ? h`Pushboat ${version} is ready to install. Press Pause, and wait until no lane runs. Then run <code>${command}</code> in Terminal, and press Resume.`
    : at ? `This is the newest version. Pushboat looked ${PB.ago(PB.state.now - at)}.` : 'Pushboat does not know the newest version yet.';
  const look = h`<button class="btn" data-key="look" data-do="${JSON.stringify({ newest: 'look' })}">Look now</button>`;
  return h`${PB.line('Version', text, h`<div class="pair ver"><b>${PB.version(PB.state)}</b>${look}</div>`)}${PB.line('Tell me about a new version', 'Pushboat asks GitHub once a day for the number of the newest version. The request has nothing about you or your project in it. Pushboat installs nothing by itself.', PB.toggle('updates', s.updates, 'Tell me about a new version'))}`;
};
PB.settingsGeneral = (s) => {
  const looks = [['color', 'Used for what is selected, running or merged.'], ['look', 'System follows the light or dark setting of the device you are on.'], ['text_size', 'Rows, buttons and panels grow with it.']];
  return h`<section class="sec" data-key="general">${looks.map(([name, text]) => PB.line(PB.LOOKS[name][0], text, PB.looks(name)))}${PB.line('Keep this Mac awake', 'Only while a lane is running.', PB.toggle('awake', s.awake, 'Keep this Mac awake'))}${PB.line('Tell me when something needs me', 'A Mac notification. The phone shows the same question on this page.', PB.toggle('notify', s.notify, 'Tell me when something needs me'))}${PB.settingsVersion(s)}${PB.line('Pushboat is free and open source', 'A star on GitHub helps other people find it.', h`<div class="pair">${PB.out('Docs', PB.DOCS)}${PB.out('Report a problem', PB.GITHUB + '/issues/new/choose')}${PB.out('Star on GitHub', PB.GITHUB)}</div>`, 'about')}</section>`;
};
/* Project and Issues are asked by setup's own page code, which only the Mac itself may read */
PB.fromSetup = (body) => (PB.setupData ? body(PB.setupData) : PB.card('mac-only', '', h`<p class="none" role="status">${PB.refused || 'Looking at this Mac and GitHub.'}</p>`));
PB.settingsProject = () => h`${PB.fromSetup((s) => h`${PB.asks.repo(s, 'Repository')}${PB.asks.agents(s, 'The agents’ name on GitHub')}${PB.asks.test(s, 'How Pushboat tests a change')}`)}${PB.settingsRules()}`;
PB.settingsIssues = (s) => h`${PB.fromSetup((mine) => PB.asks.issues(mine, 'Where your issues are'))}${PB.card('line', '', PB.line('Line up new work by itself', 'When fewer than 3 issues can start, one model call sorts your backlog. Pushboat then writes up to 6 new issues, marks them ready, and closes the issues that they cover.', PB.toggle('line_up', s.line_up, 'Line up new work by itself')))}`;
PB.settingsWork = (s) => {
  const limits = [[60, '60 minutes'], [90, '90 minutes'], [120, '2 hours']];
  const goals = [[30, '30 minutes'], [45, '45 minutes'], [60, '1 hour'], [90, '90 minutes'], [0, 'No goal']];
  const mine = { merge: s.merge, lanes: s.lanes, public: s.public, disk: s.lane_disk || { value: '', choices: [] } };
  const rows = [
    PB.line('Time limit for one issue', 'With no pull request by then, the writer stops, its work is saved, and you are asked whether to split it.', PB.options('limit_minutes', s.limit_minutes, limits, 'Time limit')),
    PB.line('Goal from start to merged', 'Shown beside the figure on Overview.', PB.options('goal_minutes', s.goal_minutes, goals, 'Goal from start to merged')),
    PB.line('Full record of each run', 'What its agent read, ran and said, with parts of your code. It is on this Mac only, and Pushboat deletes it after this time.', PB.options('keep_days', s.keep_days, [[7, '7 days'], [30, '30 days'], [90, '90 days']], 'Full record of each run')),
  ];
  return h`${PB.asks.ask(mine, 'merge')}${PB.asks.many(mine, 'lanes')}${!s.public && PB.card('kept', '', PB.line('What a working copy keeps', 'On a private project a working copy keeps its build output for the next issue. That is faster. It also keeps whatever the last issue left there.', ''))}${PB.asks.where(mine, 'lanes_disk')}${PB.card('limits', 'Limits', rows)}`;
};

/* who does each job: the settings hold short names ("claude", "sonnet"), the lists show full ones */
PB.ROLES = [['writer', 'Writer', 'Takes an issue and opens the pull request.'], ['reviewer', 'Reviewer', 'Reads the change with fresh eyes and can block it.'], ['investigation', 'Investigation', 'Finds out why an issue is stuck, before you are asked.'], ['planning', 'Lining up work', 'Sorts the backlog, when that is switched on.']];
PB.agentName = (id) => PB.state.roles.agents.find((n) => n === id || n.toLowerCase().split(' ')[0] === id) || id;
PB.agentId = (name) => name.toLowerCase().split(' ')[0];
PB.modelName = (models, id) => models.find((n) => n.toLowerCase() === String(id).toLowerCase()) || id;
/* what agents can use. PB.ui.level is a choice that waits: for a yes when it opens more, for Claude's token when the sandbox was off */
PB.agentsUse = (s) => {
  const b = s.sandbox, wants = PB.ui.level && PB.ui.level !== b.level ? PB.ui.level : '', t = s.test, boxed = b.level !== 'off';
  const levels = h`<div class="cards">${Object.entries(PB.LEVELS).map(([level, [name, text]]) => PB.radio('sandbox', level, wants || b.level, name, text))}</div>`;
  const [name, , opens] = PB.LEVELS[wants || b.level], keep = h`<button class="btn" data-key="keep" data-act="keep">Keep ${PB.LEVELS[b.level][0]}</button>`;
  const token = h`${PB.status({ k: 'warn', w: 'Needs you', head: 'Claude needs a token of its own', text: h`Pushboat closes your Keychain to agents. This command makes a token. <code>claude setup-token</code>` }, PB.setupButton({ fix: 'Copy the command', main: true, copy: 'claude setup-token' }))}${PB.tokenAsk()}`;
  const waits = wants && (PB.lower(b.level, wants) ? PB.status({ k: 'warn', w: 'Needs you', head: `Do you want to use ${name}?`, text: opens }, h`<div class="pair">${keep}${PB.press(`Use ${name}`, { sandbox: wants })}</div>`) : token);
  const own = b.token === 'missing' ? token : b.token === 'saved' && h`${PB.status({ k: 'yes', w: 'Saved', head: 'Claude’s own token', text: 'It is in the Keychain of this Mac. A token works for one year.' }, PB.showButton('token', 'Use another'))}${PB.ui.shown.token && token}`;
  const kits = h`${PB.line(h`Apple apps ${PB.trying}`, 'Agents can use Apple’s build tools, for Swift and Xcode projects. They cannot use the Simulator. For that, choose Light.', PB.toggle('apple', b.apple, 'Apple apps'), 'apple')}${PB.line(h`Folder watching ${PB.trying}`, 'For tools that wait until a file changes, such as a server that reloads. Agents can then see the names of some files outside their copy of the project.', PB.toggle('watch', b.watch, 'Folder watching'), 'watch')}`;
  const folders = h`${PB.line('Folders that agents may also read', 'For example, a folder with tools.', '')}${b.read.map((f) => h`<div class="set" data-key="${f}"><div class="g"><b><code>${f}</code></b></div>${PB.press('Remove', { close: f })}</div>`)}${PB.field('add', h`<input type="text" id="folder" aria-label="Folder" placeholder="For example ~/tools"><button class="btn" data-act="folder">Add</button>`, 'Agents cannot change what is in it.')}`;
  const last = t.trial && [t.command, PB.ui.command].includes(t.trial.command) && PB.tried(s, t.trial.command);
  const tests = t.how === 'written' && h`${PB.line('Your tests', 'Make sure that they pass with this choice.', PB.press('Test now', { test: t.command }))}${last}`;
  return PB.card('use', 'What agents can use', h`<p class="said-top">This is for each agent and each test that starts from now on.</p>${levels}<div class="under" data-key="under">${waits || (boxed && h`${own}${b.level === 'hidden' && kits}${tests}${b.level === 'hidden' && folders}`)}</div>`);
};
PB.lower = (from, to) => Object.keys(PB.LEVELS).indexOf(to) > Object.keys(PB.LEVELS).indexOf(from);
PB.settingsAgents = (s) => {
  const { agents, models } = PB.state.roles;
  const jobs = PB.ROLES.map(([role, head, text]) => {
    const chosen = s.roles[role] || {}, agent = PB.agentName(chosen.agent), list = models[agent] || [];
    const pair = h`<div class="pair">${PB.options('agent:' + role, agent, agents.map((a) => [a, a]), head + ' agent')}${PB.options('model:' + role, PB.modelName(list, chosen.model), list.map((m) => [m, m]), head + ' model')}</div>`;
    return PB.line(head, text, pair, role);
  });
  return h`<section class="sec" data-key="jobs"><div class="sh"><h2>Who does what</h2></div>${jobs}</section>${PB.fromSetup(PB.agentsUse)}<section class="sec" data-key="agents"><div class="sh"><h2>Agents on this Mac</h2></div>${PB.state.agents.map((c) => PB.status(c))}</section>`;
};
PB.settingsRules = () => h`<section class="sec" data-key="rules"><div class="sh"><h2>This project’s rules</h2></div><p class="said-top">They live in the project as plain files. Edit one, or ask Claude Code to do it. A change applies from the next issue.</p>${PB.state.rules.map((r) => PB.line(r.head, r.text, h`<code>${r.file}</code>`))}</section>`;
PB.settingsConnect = () => PB.card('connect', 'Connections', PB.state.connections.map((c) => PB.status(c, c.phone !== undefined ? PB.toggle('phone', c.phone, 'Your phone') : PB.fixButton(c))));

PB.views.settings = () => {
  const s = PB.state.settings, tab = PB.ui.tab;
  const tabs = PB.seg('Settings sections', PB.SECTIONS.map(([id, name]) => [name, tab === id, PB.act('tab', id)]));
  const body = { general: PB.settingsGeneral, project: PB.settingsProject, issues: PB.settingsIssues, work: PB.settingsWork, agents: PB.settingsAgents, connect: PB.settingsConnect }[tab](s);
  return h`<div class="top"><h1 class="g">Settings</h1></div><div class="scr">${tabs}</div><div class="cols">${body}</div>`;
};

PB.set = (name, value) => PB.send({ set: { [name]: value } });
PB.step = (name, by, most) => PB.set(name, Math.max(1, Math.min(most, PB.state.settings[name] + +by)));
Object.assign(PB.acts, {
  tab: (id) => { Object.assign(PB.ui, { tab: id, shown: {}, how: '', level: '', merge: '', repo: '' }); PB.render(); if (PB.asksSetup()) PB.refresh(); },
  sandbox: (on, el) => {
    const b = PB.setupData.sandbox, level = el.value, waits = PB.lower(b.level, level) || (b.level === 'off' && b.token === 'missing');
    PB.ui.level = waits ? level : '';
    if (waits || level === b.level) return PB.render();
    PB.setupData = { ...PB.setupData, sandbox: { ...b, level } };
    PB.send({ setup: { sandbox: level } });
  },
  keep: () => { PB.ui.level = ''; PB.render(); },
  apple: (on) => PB.send({ setup: { apple: on } }),
  watch: (on) => PB.send({ setup: { watch: on } }),
  folder: () => {
    const box = document.getElementById('folder'), folder = box.value.trim();
    if (folder) PB.send({ setup: { folder } }).then((added) => { if (added) box.value = ''; }); /* a refused one stays, to be corrected */
  },
  lanes_disk: (on, el) => PB.set('lanes_disk', el.value),
  lanes: (by) => PB.step('lanes', by, 8),
  text_size: (v) => PB.set('text_size', v),
  awake: (on) => PB.set('awake', on),
  notify: (on) => PB.set('notify', on),
  updates: (on) => PB.set('updates', on),
  line_up: (on) => PB.set('line_up', on),
  merge: (yes, el) => PB.chooseMerge(yes, el, (merge) => PB.set('merge', merge)),
  limit_minutes: (v) => PB.set('limit_minutes', +v),
  goal_minutes: (v) => PB.set('goal_minutes', +v),
  keep_days: (v) => PB.set('keep_days', +v),
});
/* the two lists of a job. A new agent starts on its second model where it has one, which is Sonnet for Claude Code */
PB.chooseRole = (field, role, value) => {
  const roles = { ...PB.state.settings.roles }, was = roles[role] || {};
  if (field === 'agent') {
    const list = PB.state.roles.models[value] || [];
    roles[role] = { ...was, agent: PB.agentId(value), model: String(list[1] || list[0] || '').toLowerCase() };
  } else roles[role] = { ...was, model: value.toLowerCase() };
  PB.set('roles', roles);
};
PB.ROLES.forEach(([role]) => ['agent', 'model'].forEach((field) => { PB.acts[field + ':' + role] = (value) => PB.chooseRole(field, role, value); }));
