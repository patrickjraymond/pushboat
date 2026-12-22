/* Settings: five short sections. Each control sends the one setting it changes. */
PB.SECTIONS = [['general', 'General'], ['lanes', 'Lanes and merging'], ['agents', 'Agents'], ['rules', 'Rules'], ['connect', 'Connections']];
PB.line = (head, text, control, key) => h`<div class="set" data-key="${key || head}"><div class="g"><b>${head}</b><span class="mu fs">${text}</span></div>${control}</div>`;
PB.options = (name, value, choices, label) => h`<select aria-label="${label}" data-change="${name}" data-value="${value}">${choices.map(([v, t]) => h`<option value="${v}">${t}</option>`)}</select>`;
PB.toggle = (name, on, label) => h`<input class="sw" type="checkbox" aria-label="${label}" data-change="${name}"${on ? PB.raw(' checked') : ''}>`;
PB.stepper = (name, value, one) => h`<div class="stepr"><button class="btn" aria-label="One ${one} fewer" data-act="${name}" data-arg="-1">−</button><b>${value}</b><button class="btn" aria-label="One ${one} more" data-act="${name}" data-arg="1">+</button></div>`;
PB.setupLink = h`<a class="btn cd" href="#setup">Open setup</a>`;

PB.settingsGeneral = (s) => {
  const looks = [['color', 'Used for what is selected, running or merged.'], ['look', 'System follows the light or dark setting of the device you are on.'], ['text_size', 'Rows, buttons and panels grow with it.']];
  return h`<section class="sec" data-key="general">${looks.map(([name, text]) => PB.line(PB.LOOKS[name][0], text, PB.looks(name)))}${PB.line('Keep this Mac awake', 'Only while a lane is running.', PB.toggle('awake', s.awake, 'Keep this Mac awake'))}${PB.line('Tell me when something needs me', 'A Mac notification. The phone shows the same question on this page.', PB.toggle('notify', s.notify, 'Tell me when something needs me'))}${PB.line('Setup', 'Every answer from the first day, ready to change.', PB.setupLink)}</section>`;
};
PB.MERGES = [['ask', 'Ask me every time', 'Where every new install starts.'], ['protected', 'Ask me only when protected files change', 'Checks, rules, the dependency list, saved data and anything that holds secrets. Everything else merges once its check and review pass.'], ['auto', 'Merge by itself', 'Every change that passes its check and review. Not offered on a public repository.']];
PB.settingsLanes = (s) => {
  const limits = [[60, '60 minutes'], [90, '90 minutes'], [120, '2 hours']];
  const goals = [[30, '30 minutes'], [45, '45 minutes'], [60, '1 hour'], [90, '90 minutes'], [0, 'No goal']];
  const shares = [[70, '70%'], [80, '80%'], [90, '90%'], [100, 'Use it all']];
  const rows = [
    PB.line('Tickets at once', `Each one gets its own folder. This Mac is enough for ${s.enough.lanes}. A change applies to the next ticket.`, PB.stepper('lanes', s.lanes, 'lane')),
    PB.line('Checks at once', `Checks run beside the lanes and take turns. This Mac is enough for ${s.enough.checks}.`, PB.stepper('checks', s.checks, 'check')),
    PB.line('Time limit for one ticket', 'With no pull request by then, the writer stops, its work is saved, and you are asked whether to split it.', PB.options('limit_minutes', s.limit_minutes, limits, 'Time limit')),
    PB.line('Goal from start to merged', 'Shown beside the figure on Overview.', PB.options('goal_minutes', s.goal_minutes, goals, 'Goal from start to merged')),
    PB.line('Weekly limit for new work', 'New work stops at this share, so your own chats keep the rest.', PB.options('weekly_share', s.weekly_share, shares, 'Weekly limit for new work')),
    PB.line('Line up new work by itself', 'When fewer than 3 tickets can start, one model call sorts your backlog and marks tickets ready.', PB.toggle('line_up', s.line_up, 'Line up new work by itself')),
  ];
  const merges = PB.MERGES.map(([v, head, text]) => h`<label class="set t" data-key="${v}"><input class="rd" type="radio" name="merge" value="${v}" data-change="merge"${s.merge === v ? PB.raw(' checked') : ''}${v === 'auto' && s.public ? PB.raw(' disabled') : ''}><span class="g"><b>${head}</b><span class="mu fs">${text}</span></span></label>`);
  return h`<section class="sec" data-key="lanes"><div class="sh"><h2>Lanes</h2></div>${rows}</section><section class="sec" data-key="merging"><div class="sh"><h2>Merging</h2></div><div class="cards">${merges}</div></section>`;
};

/* who does each job: the settings hold short names ("claude", "sonnet"), the lists show full ones */
PB.ROLES = [['writer', 'Writer', 'Takes a ticket and opens the pull request.'], ['reviewer', 'Reviewer', 'Reads the change with fresh eyes and can block it.'], ['investigation', 'Investigation', 'Finds out why a ticket is stuck, before you are asked.'], ['planning', 'Lining up work', 'Sorts the backlog, when that is switched on.']];
PB.agentName = (id) => PB.state.roles.agents.find((n) => n === id || n.toLowerCase().split(' ')[0] === id) || id;
PB.agentId = (name) => name.toLowerCase().split(' ')[0];
PB.modelName = (models, id) => models.find((n) => n.toLowerCase() === String(id).toLowerCase()) || id;
PB.settingsAgents = (s) => {
  const { agents, models } = PB.state.roles;
  const jobs = PB.ROLES.map(([role, head, text]) => {
    const chosen = s.roles[role] || {}, agent = PB.agentName(chosen.agent), list = models[agent] || [];
    const pair = h`<div class="pair">${PB.options('agent:' + role, agent, agents.map((a) => [a, a]), head + ' agent')}${PB.options('model:' + role, PB.modelName(list, chosen.model), list.map((m) => [m, m]), head + ' model')}</div>`;
    return PB.line(head, text, pair, role);
  });
  return h`<section class="sec" data-key="jobs"><div class="sh"><h2>Who does what</h2></div>${jobs}</section><section class="sec" data-key="agents"><div class="sh"><h2>Agents on this Mac</h2></div>${PB.state.agents.map((c) => PB.status(c))}</section>`;
};
PB.settingsRules = () => h`<section class="sec" data-key="rules"><div class="sh"><h2>This project’s rules</h2></div><p class="said-top">They live in the project as plain files. Edit one, or ask the setup skill in Claude Code. A change applies from the next ticket.</p>${PB.state.rules.map((r) => PB.line(r.head, r.text, h`<code>${r.file}</code>`))}</section>`;
PB.settingsConnect = () => h`<section class="sec" data-key="connect"><div class="sh"><h2>Connections</h2></div>${PB.state.connections.map((c) => PB.status(c, c.setup && PB.setupLink))}</section>`;

PB.views.settings = () => {
  const s = PB.state.settings, tab = PB.ui.tab;
  const tabs = PB.seg('Settings sections', PB.SECTIONS.map(([id, name]) => [name, tab === id, PB.act('tab', id)]));
  const body = { general: PB.settingsGeneral, lanes: PB.settingsLanes, agents: PB.settingsAgents, rules: PB.settingsRules, connect: PB.settingsConnect }[tab](s);
  return h`<div class="top"><h1 class="g">Settings</h1></div><div class="scr">${tabs}</div><div class="cols">${body}</div>`;
};

PB.set = (name, value) => PB.send({ set: { [name]: value } });
PB.step = (name, by, most) => PB.set(name, Math.max(1, Math.min(most, PB.state.settings[name] + +by)));
Object.assign(PB.acts, {
  tab: (id) => { PB.ui.tab = id; PB.render(); },
  lanes: (by) => PB.step('lanes', by, 8),
  checks: (by) => PB.step('checks', by, 4),
  text_size: (v) => PB.set('text_size', v),
  awake: (on) => PB.set('awake', on),
  notify: (on) => PB.set('notify', on),
  line_up: (on) => PB.set('line_up', on),
  merge: (on, el) => PB.set('merge', el.value),
  limit_minutes: (v) => PB.set('limit_minutes', +v),
  goal_minutes: (v) => PB.set('goal_minutes', +v),
  weekly_share: (v) => PB.set('weekly_share', +v),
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
