/* First-time setup, at #setup: six steps in the app's own frame. PB.asks holds what is asked, and Settings shows the same.
It draws GET /api/setup, and every answer goes back as POST /api/do {"setup": {...}}. Only the Mac itself may do either.

GET /api/setup is:
{ "login": "larkspur", "account": "own" | "separate",
  "repo": "owner/name" or "", "repos": ["owner/name"], "shared": the ones of them that someone else owns,
  "main": "main", "branches": the ones that can be worked from, the default one first,
  "checks": [{"step", "k", "w", "head", "text", "fix", "main", and one of "do", "form", "copy" or "link", which can have a "code" to enter there}],
  "steps": [{"id": "in" | "project" | "agents" | "tests" | "issues" | "settings", "need": what is missing, or ""}],
  "test": {"how": "written" | "github" | "found" | "", "command", "source", "corrected": a found command got an option that the sandbox needs,
           "better": the saved command with that option, or "",
           "trial": {"command", "state": "running" | "passed" | "failed" | "options", "seconds", "text", "better": the command when it lacks an
                     option, "ask": true when it failed and may be tried with less around it, "lower": then the level where it passes, "none", or "" before that} or null},
  "sandbox": {"level": "hidden" | "light" | "off", "read": [folders that agents may also read], "apple": bool, "watch": bool, "token": "key" | "saved" | "missing"},
  "tracker": "github" | "linear", "linear": {"key_url", "saved", "label", "team", "teams": [[key, name]]},
  "ready": {"text": who can mark one ready, "warning": what to know on a public repository, or ""},
  "lanes": 2, "disk": {"value", "choices": [[name, label]]}, "merge": "ask" | "protected" | "auto", "public": bool,
  "needs": what is still missing, in words, "started": true once setup was finished }

A line's "form" is posted to GitHub, "link" is a page of GitHub, "copy" is a command for the clipboard, and "do" is posted as it stands. With "token" it
also asks for Claude's own token. The answers are {"setup": {"sandbox" | "claude_token" | "folder" | "close" | "repo" | "branch" | "tracker" | "linear_key" | "team" | "label" | "disk" | "merge" | "account": a word}},
{"setup": {"lanes": 3}}, {"setup": {"apple": true}}, {"setup": {"watch": true}}, {"setup": {"test": "npm test"}}, {"setup": {"ready": "Ready"}}, {"setup": {"open": "users"}} and
{"setup": {"sign_in" | "get_claude" | "prepare" | "install" | "look" | "phone" | "practice" | "start" | "lower": true}}.                                          */
PB.answer = (name, value) => JSON.stringify({ setup: { [name]: value } });
PB.choose = (setup) => PB.send({ setup }, setup);
PB.card = (name, title, body) => h`<section class="sec" data-key="${name}">${title && h`<div class="sh"><h2>${title}</h2></div>`}${body}</section>`;
PB.radio = (name, value, chosen, head, text, off) => h`<label class="set t" data-key="${name}-${value}"><input class="rd" type="radio" name="${name}" value="${value}" data-change="${name}"${chosen === value ? PB.raw(' checked') : ''}${off ? PB.raw(' disabled') : ''}><span class="g"><b>${head}</b><span class="mu fs">${text}</span></span></label>`;
PB.trying = h`<span class="tag">Experimental</span>`; /* what its maker has not used in his own work yet */
PB.press = (words, setup, main) => h`<button class="btn${main ? ' pri' : ''}" data-key="${words}" data-do="${JSON.stringify({ setup })}">${words}</button>`;
PB.showButton = (what, words) => h`<button class="btn" data-key="show-${what}" data-act="show" data-arg="${what}" aria-expanded="${String(!!PB.ui.shown[what])}">${PB.ui.shown[what] ? 'Hide' : words}</button>`;
PB.setupButton = (c) => {
  if (!c.fix) return '';
  const look = 'btn' + (c.main ? ' pri' : '');
  if (c.form) {
    const url = /^(https:\/\/github\.com\/|\/(?!\/))/.test(c.form.post) ? c.form.post : '';
    return url && h`<form method="post" action="${url}">${Object.entries(c.form.fields).map(([n, v]) => h`<input type="hidden" name="${n}" value="${v}">`)}<button class="${look}" type="submit">${c.fix}</button></form>`;
  }
  if (c.link) return /^https:\/\/github\.com\//.test(c.link) && h`<a class="${look}" href="${c.link}" target="_blank" rel="noreferrer">${c.fix}</a>`;
  if (c.copy) return h`<button class="${look}" data-act="copy-words" data-arg="${c.copy}">${PB.ui.copied === c.copy ? 'Copied' : c.fix}</button>`;
  return h`<button class="${look}" data-do="${JSON.stringify(c.do)}">${c.fix}</button>`;
};
PB.setupRows = (s, step) => s.checks.filter((c) => c.step === step).map((c) => h`${PB.status(c.copy || c.code ? { ...c, text: h`${c.text} <code>${c.copy || c.code}</code>` } : c, PB.setupButton(c))}${c.token && PB.tokenAsk()}`);
/* a key's field shows dots. It is no password field, because a browser offers to keep what goes into one of those */
PB.secret = (id, label, words) => h`<input type="text" class="secret" id="${id}" aria-label="${label}" placeholder="${words}" autocomplete="off" autocapitalize="off" autocorrect="off" spellcheck="false" data-1p-ignore data-lpignore="true">`;
/* a field with its button, and one line under them: what helps, or what is wrong */
PB.field = (key, parts, hint) => h`<div class="fld" data-key="${key}"><div class="kr">${parts}</div><p class="hint">${hint}</p></div>`;
PB.tokenAsk = () => h`<div class="under" data-key="token"><div class="steps"><ol><li>Open Terminal, paste the command and press Return.</li><li>Your browser opens. Allow it there.</li><li>Terminal then shows a long line that starts with <code>sk-ant-</code>. Copy it and paste it here. Claude makes this token only for a paid plan.</li></ol></div>${PB.field('field', h`${PB.secret('claude-token', 'Claude’s token', 'Paste the token')}<button class="btn pri" data-act="claude-token">Save</button>`, 'Pushboat keeps it in the Keychain of this Mac and gives it only to Claude.')}</div>`;

/* what agents can use: [its name, what it means, what opens for who comes from a level above] */
PB.LEVELS = {
  hidden: ['Files hidden', 'Agents see only their copy of the project and the tools on this Mac. Your other files and your sign-ins are hidden. Claude’s own sign-in goes with the agent, and agents can use the internet.', ''],
  light: ['Light', 'Agents can use this Mac as you can, but not Pushboat’s own page and keys, the Keychain or your GitHub sign-in. It stops mistakes, not an attack.', 'Light stops mistakes. It does not stop an agent that was misled by text in a package, a web page or an issue. Such an agent can read and change every file in this Mac account, and can start programs that use your Keychain. Do not use Light in a Mac account that holds signing certificates, an App Store key, or a GitHub sign-in for other projects. The Simulator needs Light. Run it in a Mac account, or on a Mac, that holds none of these.'],
  off: ['Off', 'Agents can use this Mac as you can.', 'Agents can then read and change your files and use your sign-ins.'],
};
/* how the last trial of this command went */
PB.tried = (s, command) => {
  const t = s.test.trial, again = PB.press('Test it again', { test: command });
  if (!t || t.command !== command) return '';
  const [lower, , opens] = PB.LEVELS[t.lower] || [], here = PB.LEVELS[s.sandbox.level][0];
  const said = t.text || 'It said nothing.', head = t.lower === 'none' ? 'It did not pass without the sandbox either' : lower || t.ask ? `It did not pass with ${here}` : 'It did not pass';
  const failed = lower
    ? PB.status({ k: 'no', w: 'Failed', head, text: PB.ui.shown.said ? said : 'It uses something that is closed there.' }, h`<div class="pair">${PB.showButton('said', 'Show what it said')}${again}</div>`)
    : PB.status({ k: 'no', w: 'Failed', head, text: said }, again);
  const ask = t.ask && PB.status({ k: 'warn', w: 'Needs you', head: 'Do you want to try it once without the sandbox?', text: 'This shows whether the sandbox is the cause. The code of your project then runs with all your rights.' }, PB.press('Try it once', { lower: true }));
  return {
    running: PB.status({ k: 'mu', w: 'Testing', head: 'Pushboat runs it now', text: 'In a new copy of your project. You can wait here.' }),
    passed: PB.status({ k: 'yes', w: 'Passed', head: 'It works', text: `It took ${PB.took(t.seconds)}. It is saved in .pushboat/check.md.` }),
    options: PB.withOptions(t.better),
    failed: h`${failed}${ask}${lower && PB.status({ k: 'warn', w: 'Needs you', head: `It passes with ${lower}`, text: opens }, PB.press(`Use ${lower}`, { sandbox: t.lower }, true))}`,
  }[t.state];
};
PB.withOptions = (better) => PB.status({ k: 'warn', w: 'Needs you', head: 'This command needs a small change', text: h`Swift and Xcode start a sandbox of their own. macOS allows no sandbox inside another, so theirs must be off. Pushboat’s own stays on.<br><code>${better}</code>` }, h`<button class="btn pri" data-key="use" data-act="use-command" data-arg="${better}">Use this command</button>`);

/* ---------- what is asked */
PB.asks = {
  account: (s) => PB.card('account', '', s.sandbox.level === 'hidden' ? PB.line('Your files', `${PB.LEVELS.hidden[1]} You can change this later in Settings.`, '') : h`${PB.line('This Mac account', 'The agents can read the files in this account. For more protection, use a separate one. That is experimental.', PB.showButton('account', 'Use a separate account'))}${PB.ui.shown.account && h`<div class="steps"><ol><li>Create a new user in System Settings.</li><li>In this account, run <code>pushboat stop</code>. This page then stops, so read the other steps first.</li><li>Log in as the new user. Install Pushboat there.</li><li>Run <code>pushboat setup</code>. It starts here, at step one.</li></ol>${PB.press('Open Users & Groups', { open: 'users' })}</div>`}`),
  repo: (s, title) => {
    const own = s.repos.filter((r) => !s.shared.includes(r)), group = (label, list) => list.length > 0 && h`<optgroup label="${label}">${list.map((r) => h`<option value="${r}">${r}</option>`)}</optgroup>`;
    const wants = PB.ui.repo, other = wants === true ? 'the practice project' : wants;
    const sure = wants && PB.status({ k: 'warn', w: 'Needs you', head: `Do you want to change to ${other}?`, text: `Pushboat removes its working copies of ${s.repo} from this Mac. One full copy stays, with the work on every issue. Agents have Files hidden again, and can read no other folder.${s.tracker === 'linear' ? ' Pushboat also pauses, because it keeps taking issues from the same Linear team. Choose the team or the label for the new project in Settings, Issues, and then press Resume.' : ''}` }, h`<div class="pair"><button class="btn" data-key="keep" data-act="repo-keep">Keep ${s.repo.split('/').pop()}</button><button class="btn" data-key="move" data-act="repo-move">Change</button></div>`);
    const list = s.repos.length ? h`<select aria-label="Repository" data-change="setup-repo" data-value="${typeof wants === 'string' && wants || s.repo}">${!s.repo && h`<option value="">Choose one</option>`}${group('Yours', own)}${group('Shared with you', s.shared)}</select>` : h`<span class="mu">None found</span>`;
    const theirs = s.shared.includes(s.repo) && PB.line(`This repository belongs to ${s.repo.split('/')[0]}`, 'They must allow the agents to use it. The next step has the page to send them.', '', 'theirs');
    return PB.card('repo', title, h`${PB.line('Repository', s.login ? `You are signed in as ${s.login}. The list shows every repository that you can change.` : 'Sign in to GitHub first.', list)}${sure}${theirs}${s.branches.length > 0 && PB.line('Branch', 'Each change starts from this branch and goes back into it.', PB.options('setup-branch', s.main, s.branches.map((b) => [b, b]), 'Branch'))}`);
  },
  missing: () => PB.card('missing', '', h`${PB.line('Is your repository not in the list?', 'There are three possible reasons.', PB.showButton('missing', 'Show me'))}${PB.ui.shown.missing && h`${PB.line('The name above is not yours', 'Go back one step and sign in again.', '')}${PB.line('It belongs to a company', 'An owner of the company must give your account write access.', '')}${PB.line('Your code is only on this Mac', h`Open Terminal in the folder of your project and run <code>gh repo create --source=. --private --push</code>`, '', 'local')}`}${PB.line('Do you only want to try it?', 'Pushboat makes a small private practice project with four issues on your GitHub account. You can delete it later.', h`<button class="btn" data-key="practice" data-act="practice">Use a practice project</button>`)}`),
  agents: (s, title) => PB.card('agents', title, PB.setupRows(s, 'agents')),
  test: (s, title) => {
    const t = s.test, settled = t.how === 'written' || t.how === 'github', how = PB.ui.how, own = how === 'own' ? PB.ui.command.trim() : how === 'found' ? t.command : '';
    const now = t.how === 'written' ? PB.status({ k: 'yes', w: 'Saved', head: h`<code>${t.command}</code>`, text: `In ${t.source}. Pushboat runs it on every change.` }, PB.showButton('test', 'Change it')) : PB.status({ k: 'yes', w: 'Found', head: 'GitHub tests your project', text: 'Pushboat waits for those checks on every change.' }, PB.showButton('test', 'Use a command'));
    const tried = own && PB.tried(s, own), kit = s.sandbox.apple && s.sandbox.level === 'hidden' && PB.status({ k: 'yes', w: 'On', head: 'Apple apps', text: 'This project has Swift or Xcode files, so agents can use Apple’s build tools. They cannot use the Simulator. For that, choose Light in Settings.' });
    const ask = own && !tried && PB.status({ k: 'warn', w: 'Needs you', head: 'Test it once', text: `Pushboat runs it in a new copy of your project. If it passes, Pushboat saves it in .pushboat/check.md on ${s.main}.` }, PB.press('Test it', { test: own }, true));
    const choices = h`<div class="cards">${t.command && !settled && PB.radio('how', 'found', how, h`Use <code>${t.command}</code>`, `Pushboat found this command in ${t.source}.${t.corrected ? ' Its option turns off the tool’s own sandbox, because macOS allows no sandbox inside another.' : ''}`)}${PB.radio('how', 'own', how, settled || !t.command ? 'Use a command' : 'Use another command', 'The command that you normally run to test your project.')}${!settled && PB.radio('how', 'none', how, 'I do not have tests yet', 'You need one test before an agent can start. Claude can write it for you.')}</div>${how === 'own' && h`<div class="kr" data-key="own"><input type="text" id="command" aria-label="Your test command" placeholder="make test" value="${PB.ui.command}" data-input="command"></div>`}${(ask || tried) && h`<div class="under" data-key="tried">${tried || ask}</div>`}${how === 'none' && h`<div class="under" data-key="none">${PB.status({ k: 'warn', w: 'Needs you', head: 'Ask Claude for a first test', text: 'Paste the prompt into Claude Code, in the folder of your project. Then come back and press Look again.' }, h`<div class="pair">${PB.copyPrompt('test')}${PB.press('Look again', { look: true })}</div>`)}</div>`}`;
    return PB.card('test', title, h`${settled && now}${t.better && !PB.ui.shown.test && PB.withOptions(t.better)}${(!settled || PB.ui.shown.test) && choices}${kit && h`<div class="under" data-key="kit">${kit}</div>`}`);
  },
  issues: (s, title) => {
    const linear = s.tracker === 'linear', l = s.linear;
    const another = linear && l.saved && PB.line('Linear’s key', 'It is in the Keychain of this Mac. Use another one if Linear refuses it.', PB.showButton('linear-key', 'Use another'));
    const key = linear && (!l.saved || PB.ui.shown['linear-key']) && h`<div class="steps"><b>Connect Linear with a key</b><ol><li>Press the button. It opens <b>Security &amp; Access</b> in your Linear settings.</li><li>Under <b>Personal API keys</b>, create a key. Name it Pushboat.</li><li>Allow it to read and write, and choose your team.</li><li>Copy the key and paste it here.</li></ol></div>${PB.field('key', h`${PB.safeUrl(l.key_url) && h`<a class="btn" href="${l.key_url}" target="_blank" rel="noopener">Open Linear</a>`}${PB.secret('linear-key', 'Linear key', 'Paste the key')}<button class="btn pri" data-act="setup-key">Connect</button>`, 'Pushboat keeps it in the Keychain of this Mac and gives it only to Linear.')}`;
    const rows = PB.setupRows(s, 'issues'), team = linear && l.teams.length > 0 && PB.line('Team', 'Pushboat takes issues from this team only.', PB.options('setup-team', l.team, [...(l.team ? [] : [['', 'Choose one']]), ...l.teams], 'Team'));
    const which = [['', 'Every issue in Ready'], ['pushboat', 'Only with the label pushboat']];
    if (l.label && l.label !== 'pushboat') which.push([l.label, `Only with the label ${l.label}`]);
    const some = linear && l.team && PB.line('Which issues can Pushboat take?', 'Use the label if other people or tools also take issues from Ready.', PB.options('setup-label', l.label, which, 'Which issues'));
    return PB.card('issues', title, h`<div class="cards two-up">${PB.radio('setup-tracker', 'github', s.tracker, 'GitHub Issues', 'The Issues page of your repository.')}${PB.radio('setup-tracker', 'linear', s.tracker, 'Linear', 'One of your teams in Linear.')}</div><div class="under" data-key="${s.tracker}">${!l.saved && key}${linear ? rows.slice(0, 1) : rows}${another}${l.saved && key}${team}${linear && rows.slice(1)}${some}</div>${!linear && s.ready.warning && h`<p class="note">${s.ready.warning}</p>`}`);
  },
  other: () => PB.card('other', '', PB.line('Do you use another tool?', 'For example Jira, Trello or Notion. Tell us which one to add next.', h`<a class="btn" href="https://github.com/patrickjraymond/pushboat/issues/new?template=another-tool.yml" target="_blank" rel="noopener">Suggest a tool</a>`)),
  ask: (s, change) => {
    const wants = PB.ui.merge || s.merge, sure = wants !== s.merge && PB.status({ k: 'warn', w: 'Needs you', head: 'Do you want to use “Do not ask me”?', text: 'Changes then go in when your tests and an AI review pass, and no person reads them first.' }, h`<div class="pair"><button class="btn" data-key="keep" data-act="merge-keep">Keep asking me</button><button class="btn" data-key="auto" data-act="${change}" data-arg="yes">Do not ask me</button></div>`);
    return PB.card('ask', 'When should Pushboat ask you?', h`<div class="cards">${PB.radio(change, 'ask', wants, 'Ask me before each change goes in', 'Best for your first issues.')}${PB.radio(change, 'protected', wants, 'Ask me only for important files', 'For example, the list of packages, build scripts, or files that can hold passwords.')}${PB.radio(change, 'auto', wants, h`Do not ask me ${PB.trying}`, s.public ? 'Not offered on a public repository.' : 'A change goes in when your tests and a review pass. Pushboat still asks when an agent could not build a part of the issue, when a change does something important that the issue did not ask for, and when you took the issue back. It also asks about its own rules, signing, permissions, and the files on your own list in CODEOWNERS. Without that list, it asks about build scripts too.', s.public)}</div>${sure && h`<div class="under" data-key="sure">${sure}</div>`}`);
  },
  many: (s, change) => PB.card('many', '', PB.line('Issues at the same time', 'Each one gets its own lane.', PB.stepper(change, s.lanes, 'lane'))),
  where: (s, change) => s.disk.choices.length > 1 && PB.card('where', 'Where should the working copies go?', h`<p class="said-top">For each issue, Pushboat makes a copy of your project and works there. You see this question because an external drive is connected.</p><div class="cards two-up">${[...s.disk.choices].sort((a, b) => !!a[0] - !!b[0]).map(([v, label]) => PB.radio(change, v, s.disk.value, label, v ? 'For very large apps. It must stay connected. Other accounts on this Mac can often read what is on it.' : 'Right for most projects.'))}</div>`),
};
/* another repository, or true for the practice project. Once Pushboat works on one, leaving it waits for a second press */
PB.takeRepo = (to) => (to === true ? PB.send({ setup: { practice: true } }) : PB.choose({ repo: to }));
PB.moveTo = (to) => {
  const s = PB.setupData;
  PB.ui.repo = s.started && s.repo && to !== s.repo ? to : '';
  if (PB.ui.repo) PB.render(); else if (to !== s.repo) PB.takeRepo(to);
};
/* "Do not ask me" waits for a second press, and the other two are taken at once */
PB.chooseMerge = (yes, el, take) => {
  const merge = yes === 'yes' ? 'auto' : el.value;
  PB.ui.merge = merge === 'auto' && yes !== 'yes' ? 'auto' : '';
  if (PB.ui.merge) PB.render(); else take(merge);
};
PB.took = (seconds) => (seconds < 90 ? PB.plural(Math.max(1, seconds), 'second', 'seconds') : PB.plural(Math.round(seconds / 60), 'minute', 'minutes'));

/* ---------- the six steps */
PB.STEPS = [
  ['in', 'Sign in', 'Pushboat needs GitHub and Claude.', (s) => h`${PB.card('in', '', PB.setupRows(s, 'in'))}${PB.asks.account(s)}`, 'Complete both to go on.', '<circle cx="10" cy="7" r="3"></circle><path d="M4 16.5c.7-3 3-4.5 6-4.5s5.3 1.5 6 4.5"></path>'],
  ['project', 'Project', 'Each copy of Pushboat works on one repository at a time.', (s) => h`${PB.asks.repo(s)}${PB.asks.missing(s)}`, 'Choose a repository to go on.', '<path d="M3 6a1.5 1.5 0 0 1 1.5-1.5h3L9 6.5h6.5A1.5 1.5 0 0 1 17 8v6a1.5 1.5 0 0 1-1.5 1.5h-11A1.5 1.5 0 0 1 3 14z"></path>'],
  ['agents', 'Agents', 'With their own name on GitHub, you always see which changes are theirs.', (s) => PB.asks.agents(s), 'Do both to go on.', '<rect x="4" y="7" width="12" height="8.5" rx="2"></rect><path d="M10 7V4M7.8 10.5v1.5M12.2 10.5v1.5"></path>'],
  ['tests', 'Tests', 'If a test fails, an agent tries to correct the change, two times at most. Then Pushboat finds the cause and asks you.', (s) => PB.asks.test(s), 'Choose one that works to go on.', '<circle cx="10" cy="10" r="7"></circle><path d="M7 10.2l2.2 2.2L13.3 8"></path>'],
  ['issues', 'Issues', 'An issue is one small piece of work. Where do you keep yours?', (s) => h`${PB.asks.issues(s)}${PB.asks.other()}`, 'Connect one to go on.', '<path d="M3.5 5h13M3.5 10h13M3.5 15h8"></path>'],
  ['settings', 'Settings', "We've set up some defaults for you. You can change them now or you can change any time in settings.", (s) => h`${PB.setupRows(s, 'settings').length > 0 && PB.card('disk', '', PB.setupRows(s, 'settings'))}${PB.asks.ask(s, 'setup-merge')}${PB.asks.many(s, 'setup-lanes')}${PB.asks.where(s, 'setup-disk')}`, 'Connect the drive to go on.', '<path d="M3 6.5h7M14.5 6.5H17M3 13.5h2.5M10 13.5h7"></path><circle cx="12.2" cy="6.5" r="2.1"></circle><circle cx="7.8" cy="13.5" r="2.1"></circle>'],
];
PB.setup = () => {
  const s = PB.setupData, last = PB.STEPS.length - 1;
  const brand = h`<div class="brand">${PB.LOGO}<div><b>Pushboat</b><div class="mu fs">Setup</div></div></div>`;
  if (!s) return h`<div class="lay"><aside class="rail" aria-label="Setup">${brand}</aside><main class="panel" data-key="step"><p class="mu" role="status">${PB.down || 'Looking at this Mac and GitHub.'}</p></main></div>`;
  const need = s.steps.map((x) => x.need), open = need.findIndex(Boolean);
  if (PB.ui.step === undefined) PB.ui.step = open < 0 ? 0 : open; /* a page that was loaded again goes on where something is missing */
  const at = PB.ui.step, [, name, why, body, words] = PB.STEPS[at], good = !need[at];
  const nav = h`<nav aria-label="Setup steps"><i class="nav-on" style="--at: ${at}"></i>${PB.STEPS.map(([id, label, , , , icon], i) => h`<button class="nav" data-key="${id}" data-act="step" data-arg="${i}" aria-current="${i === at ? 'page' : 'false'}">${PB.icon(icon)}<span class="nt">${label}</span><span class="nc tick">${i !== at && !need[i] && (i < at || s.started) ? '✓' : ''}</span></button>`)}</nav>`;
  const go = at < last ? h`<button class="btn pri" data-key="go" data-act="step" data-arg="${at + 1}"${good ? '' : PB.raw(' disabled')}>Continue</button>`
    : s.started ? h`<a class="btn pri" data-key="back" href="#overview">Back to Pushboat</a>` : h`<button class="btn pri" data-key="finish" data-act="finish"${open < 0 ? '' : PB.raw(' disabled')}>Open Pushboat</button>`;
  const said = PB.down || (good ? (at === last && open >= 0 ? `First ${need[open]}.` : '') : words);
  return h`<div class="lay"><aside class="rail" aria-label="Setup">${brand}${nav}</aside><main class="panel" data-key="step-${at}"><div class="cols su2"><header><h1>${name}</h1><p>${why}</p></header>${body(s)}<footer class="sf" data-key="foot">${at > 0 && h`<button class="btn" data-key="prev" data-act="step" data-arg="${at - 1}">Back</button>`}${go}<p role="status" class="mu">${said}</p></footer></div></main></div>`;
};

/* The last press. The boat is on the screen until the page and the first list of issues are there. A refusal comes back here. */
PB.finish = async () => {
  if (PB.opening) return;
  PB.opening = true;
  let refused = '', state = null;
  const spot = PB.spot(PB.pressed);
  const ready = (async () => {
    try {
      state = await PB.call('POST', '/api/do', { setup: { start: true } });
      while (!state.demo && !state.hold && !state.ages.some(([what]) => what === 'Issues')) {
        await new Promise((done) => setTimeout(done, 400));
        state = await PB.call('GET', '/api/state');
      }
    } catch (e) { refused = PB.why(e); }
  })();
  await PB.boat({ ready, open: () => { PB.opening = false; if (refused || !state) return PB.tell(spot, false, refused || 'Pushboat is still starting. Press it again.'); PB.state = state; PB.go('overview'); } });
};

Object.assign(PB.acts, {
  step: (i) => {
    const need = PB.setupData.steps.map((x) => x.need);
    if (+i > PB.ui.step && need.slice(0, +i).some(Boolean)) return;
    Object.assign(PB.ui, { step: +i, shown: {}, how: '' });
    PB.render(); PB.top();
  },
  show: (what) => { PB.ui.shown = { ...PB.ui.shown, [what]: !PB.ui.shown[what] }; PB.render(); },
  how: (on, el) => { PB.ui.how = el.value; PB.render(); },
  command: (words) => { PB.ui.command = words; PB.render(); },
  finish: () => PB.finish(),
  'setup-tracker': (on, el) => PB.choose({ tracker: el.value }),
  'setup-repo': (repo) => repo && PB.moveTo(repo),
  practice: () => PB.moveTo(true),
  'repo-keep': () => { PB.ui.repo = ''; PB.render(); },
  'repo-move': () => { const to = PB.ui.repo; PB.ui.repo = ''; PB.takeRepo(to); },
  'setup-merge': (yes, el) => PB.chooseMerge(yes, el, (merge) => PB.choose({ merge })),
  'merge-keep': () => { PB.ui.merge = ''; PB.render(); },
  'setup-branch': (branch) => { PB.setupData = { ...PB.setupData, main: branch }; PB.send({ setup: { branch } }); },
  'setup-lanes': (by) => PB.choose({ lanes: Math.max(1, Math.min(8, PB.setupData.lanes + +by)) }),
  'setup-disk': (on, el) => { PB.setupData = { ...PB.setupData, disk: { ...PB.setupData.disk, value: el.value } }; PB.send({ setup: { disk: el.value } }); },
  'setup-team': (team) => { if (!team) return; PB.setupData = { ...PB.setupData, linear: { ...PB.setupData.linear, team } }; PB.send({ setup: { team } }); },
  'setup-label': (label) => { PB.setupData = { ...PB.setupData, linear: { ...PB.setupData.linear, label } }; PB.send({ setup: { label } }); },
  'setup-key': async () => {
    const key = document.getElementById('linear-key').value.trim();
    if (key && await PB.send({ setup: { linear_key: key } })) { PB.ui.shown['linear-key'] = false; PB.render(); } /* a refused one stays in its field, to be corrected */
  },
  'claude-token': async () => {
    const box = document.getElementById('claude-token'), token = box.value.trim(), spot = PB.spot(PB.pressed);
    if (!token || !await PB.send({ setup: { claude_token: token } }, undefined, spot)) return;
    box.value = '';
    if (PB.ui.level && PB.setupData.sandbox.token === 'saved') await PB.send({ setup: { sandbox: PB.ui.level } }, undefined, spot);
  },
  'use-command': (command) => { Object.assign(PB.ui, { how: 'own', command, shown: { ...PB.ui.shown, test: true } }); PB.send({ setup: { test: command } }); },
  phone: (on) => PB.send({ setup: { phone: on } }),
});
