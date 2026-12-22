/* First-time setup, at #setup. It draws GET /api/setup, and every answer goes back as POST /api/do {"setup": {...}}.

GET /api/setup is:
{ "account": "" | "own" | "separate",      which Mac account it runs in; "" until chosen
  "repo": "owner/name" | "", "repos": ["owner/name", ...], "main": "main",
  "checks": [{"k": "yes" | "warn" | "no" | "mu", "w": "Found", "head", "text",    the checkup lines, the agents' identity too
              "fix": "" | "Create it", "main": bool (the black button),
              and one of  "do": {...}                                   sent back as it is
                          "copy": "a command for the clipboard"
                          "form": {"post": url, "fields": {name: value}}  posted by the browser to github.com}],
  "tracker": "github" | "linear",
  "linear": {"key_url": "https://linear.app/...", "saved": bool},          the key itself is never given back
  "ready": {"text": "who can mark a ticket ready, in a sentence", "warning": "" | a sentence shown when "public"},
  "lanes": 2, "enough": {"lanes": 4}, "cores": 10, "memory": 32,
  "merge": "ask" | "protected" | "auto", "public": bool,
  "needs": ["choose an account", ...],   what is still missing, each to follow the word "First"; [] lets Start be pressed
  "started": bool }                       true once setup was finished

The answers sent, one at a time:
{"setup": {"account": "own" | "separate"}}   {"setup": {"open": "users"}}      (opens Users & Groups)
{"setup": {"ready": "Todo"}}                 the yes to a state of the Linear team that is not named Ready
{"setup": {"repo": "owner/name"}}            {"setup": {"tracker": "github" | "linear"}}
{"setup": {"linear_key": "..."}}             {"setup": {"lanes": 3}}           {"setup": {"merge": "ask"}}
{"setup": {"start": true}}                                                                                       */
PB.answer = (name, value) => JSON.stringify({ setup: { [name]: value } });
PB.radio = (name, value, chosen, head, text, more) => h`<label class="set t" data-key="${value}"><input class="rd" type="radio" name="${name}" value="${value}" data-change="setup-${name}"${chosen === value ? PB.raw(' checked') : ''}><span class="g"><b>${head}</b><span class="mu fs">${text}</span>${more}</span></label>`;
/* the chosen tracker also says who can mark a ticket ready, and warns when anyone can see the repository */
PB.trackerLine = (s, value, head, text) => {
  const chosen = s.tracker === value, warning = chosen && s.public && s.ready.warning;
  return PB.radio('tracker', value, s.tracker, head, chosen ? `${text} ${s.ready.text}` : text, warning && h`<span class="fs warning">${warning}</span>`);
};
PB.setupButton = (c, i) => {
  if (!c.fix) return '';
  const look = 'btn cd' + (c.main ? ' pri' : '');
  if (c.form) {
    const url = /^(https:\/\/github\.com\/|\/(?!\/))/.test(c.form.post) ? c.form.post : '';
    return url && h`<form method="post" action="${url}">${Object.entries(c.form.fields).map(([n, v]) => h`<input type="hidden" name="${n}" value="${v}">`)}<button class="${look}" type="submit">${c.fix}</button></form>`;
  }
  if (c.copy) return h`<button class="${look}" data-act="setup-copy" data-arg="${i}">${PB.ui.copiedCheck === c.head ? 'Copied' : c.fix}</button>`;
  return h`<button class="${look}" data-do="${JSON.stringify(c.do)}">${c.fix}</button>`;
};
PB.setupNeeds = (needs) => (needs.length > 1 ? needs.slice(0, -1).join(', ') + ' and ' + needs[needs.length - 1] : needs[0] || '');

PB.setup = () => {
  const s = PB.setupData;
  if (!s) return h`<div class="su"><p class="mu" role="status">${PB.down}</p></div>`;
  const n = s.needs.length, left = n ? PB.plural(n, 'thing needs you.', 'things need you.') : 'Everything is ready.';
  const foot = PB.down || PB.note || (n ? `First ${PB.setupNeeds(s.needs)}.` : s.account === 'separate' ? 'It starts from the new account.' : 'Mark a ticket ready and it goes to work.');
  const part = (name, title, body) => h`<section class="sec" data-key="${name}"><div class="sh"><h2>${title}</h2></div>${body}</section>`;
  const steps = s.account === 'separate' && h`<div class="steps" data-key="steps"><p>If this is already the separate account, these are done. Go on below.</p><ol><li>Create a standard user in System Settings.</li><li>In this account, run <code>pushboat stop</code>. This page stops answering then, so keep it open for the next two steps.</li><li>Sign in to the new account, install Pushboat there, and sign in to GitHub and Claude Code there: <code>gh auth login</code>, <code>claude</code>.</li><li>Run <code>pushboat setup</code> there and answer these questions again.</li></ol><p class="mu fs">Stay signed in to that account, also after a restart of this Mac, or nothing runs. Its page can be read from your own account. Its buttons answer only there, or on your phone through Tailscale.</p><button class="btn" data-do="${PB.answer('open', 'users')}">Open Users &amp; Groups</button></div>`;
  const account = h`<p>Agents can read whatever that account can read. In either one, an agent that means to can also take the GitHub sign-in and the keys Pushboat uses there.</p><div class="cards two-up">${PB.radio('account', 'own', s.account, 'My own account', 'Start right away. Agents can also reach your mail, photos, browser sign-ins and other projects.')}${PB.radio('account', 'separate', s.account, 'A separate account', 'About ten minutes more. Your mail, photos, browser, SSH keys and other projects stay out of reach.')}</div>${steps}`;
  const repos = s.repos.length
    ? h`<select aria-label="Repository" data-change="setup-repo" data-value="${s.repo}">${!s.repo && h`<option value="">Choose one</option>`}${s.repos.map((r) => h`<option value="${r}">${r}</option>`)}</select>`
    : h`<span class="mu">None found yet</span>`;
  const project = PB.line('Repository', `${s.repo ? `Its main branch is ${s.main}. ` : ''}One repository for each install.`, repos);
  const checkup = s.checks.map((c, i) => PB.status(c, PB.setupButton(c, i)));
  const linear = s.tracker === 'linear' && h`<div class="kr" data-key="key">${PB.safeUrl(s.linear.key_url) && h`<a class="btn" href="${s.linear.key_url}" target="_blank" rel="noopener">Open Linear’s key page</a>`}<input type="password" id="linear-key" autocomplete="off" aria-label="Linear key" placeholder="${s.linear.saved ? 'Saved in this Mac’s Keychain' : 'Paste the key'}"><button class="btn pk" data-act="setup-key">${s.linear.saved ? 'Saved' : 'Save'}</button></div>`;
  const tickets = h`<div class="cards two-up">${PB.trackerLine(s, 'github', 'GitHub Issues', 'No key needed. Setup adds a ready label and a ticket form.')}${PB.trackerLine(s, 'linear', 'Linear', 'Needs one key, kept in this Mac’s Keychain.')}</div>${linear}`;
  const merges = [['ask', 'Ask me every time'], ['protected', 'Ask only for protected files'], ['auto', 'Merge by itself']].filter(([v]) => !(s.public && v === 'auto'));
  const start = h`${PB.line('Tickets at once', `This Mac has ${s.cores} cores and ${s.memory} GB of memory, enough for ${s.enough.lanes}.`, PB.stepper('setup-lanes', s.lanes, 'lane'))}${PB.line('Merging', 'Every change is checked and reviewed first, whichever you pick.', PB.options('setup-merge', s.merge, merges, 'Merging'))}`;
  const go = s.started ? h`<a class="btn pri" href="#overview">Back to Pushboat</a>`
    : h`<button class="btn${n ? '' : ' pri'}" data-do="${PB.answer('start', true)}"${n ? PB.raw(' disabled') : ''}>Start Pushboat</button>`;
  return h`<div class="su" data-key="su"><header>${PB.LOGO}<h1>Set up Pushboat. <span class="hq">${left}</span></h1></header>${part('account', 'Which Mac account should it run in?', account)}${part('project', 'Project', project)}${part('checkup', 'Checkup', checkup)}${part('tickets', 'Where are your tickets?', tickets)}${part('start', 'How it starts out', start)}<footer class="sf" data-key="foot">${go}<p role="status">${foot}</p></footer></div>`;
};

Object.assign(PB.acts, {
  'setup-account': (on, el) => PB.send({ setup: { account: el.value } }),
  'setup-tracker': (on, el) => PB.send({ setup: { tracker: el.value } }),
  'setup-repo': (repo) => PB.send({ setup: { repo } }),
  'setup-merge': (merge) => PB.send({ setup: { merge } }),
  'setup-lanes': (by) => PB.send({ setup: { lanes: Math.max(1, Math.min(8, PB.setupData.lanes + +by)) } }),
  'setup-key': () => {
    const box = document.getElementById('linear-key'), key = box.value.trim();
    box.value = '';
    if (key) PB.send({ setup: { linear_key: key } });
  },
  'setup-copy': async (i) => {
    const check = PB.setupData.checks[+i];
    try { await navigator.clipboard.writeText(check.copy); } catch (e) { return PB.say('The browser did not let the page copy.'); }
    PB.ui.copiedCheck = check.head;
    PB.render();
  },
});
