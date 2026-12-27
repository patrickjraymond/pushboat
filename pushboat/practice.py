"""A small project to try Pushboat on: a page that lists birds, with tests, two planted mistakes and four issues."""
from __future__ import annotations

REPO = "pushboat-practice"
ABOUT = "A small bird list for trying Pushboat. Delete it whenever you like."
FILES = {
    ".gitignore": """node_modules/
.DS_Store
""",
    "README.md": """# Bird list

A small web page that lists bird sightings. It is a test project: nothing depends on it, and it is safe to break.

- `npm start` opens it at http://127.0.0.1:4880
- `npm test` runs the tests. There is nothing to install.

The sightings are in `data/sightings.json`. `src/sightings.js` works things out from them, and `src/page.js` turns them into the page.
""",
    "data/sightings.json": """[
  { "bird": "Robin", "place": "Mill Pond", "date": "2026-11-02" },
  { "bird": "Grey Heron", "place": "Mill Pond", "date": "2026-11-05" },
  { "bird": "Barn Owl", "place": "Church Lane", "date": "2026-10-28" },
  { "bird": "robin", "place": "Orchard Wall", "date": "2026-11-09" },
  { "bird": "Kingfisher", "place": "Stone Bridge", "date": "2026-11-14" },
  { "bird": "Goldfinch", "place": "Orchard Wall", "date": "2026-12-01" },
  { "bird": "Grey Heron", "place": "Stone Bridge", "date": "2026-11-21" },
  { "bird": "Robin", "place": "Church Lane", "date": "2026-12-03" },
  { "bird": "Goldfinch", "place": "Orchard Wall", "date": "2026-12-01" },
  { "bird": "Tawny Owl", "place": "Church Lane", "date": "2062-11-30" },
  { "bird": "Kingfisher", "place": "Mill Pond", "date": "2026-12-06" },
  { "bird": "Robin", "place": "Mill Pond", "date": "2026-12-12" }
]
""",
    "index.html": """<!doctype html>
<html lang="en">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Bird list</title>
  <link rel="stylesheet" href="style.css">
</head>
<body>
  <main id="page"></main>
  <script type="module" src="src/app.js"></script>
</body>
</html>
""",
    "package.json": """{
  "name": "pushboat-test",
  "version": "1.0.0",
  "private": true,
  "type": "module",
  "scripts": {
    "start": "node server.js",
    "test": "node --test"
  }
}
""",
    "server.js": """import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { extname, join, normalize } from 'node:path';

const root = import.meta.dirname;
const types = { '.html': 'text/html', '.js': 'text/javascript', '.css': 'text/css', '.json': 'application/json' };

createServer(async (request, response) => {
  const path = normalize(new URL(request.url, 'http://localhost').pathname);
  try {
    const body = await readFile(join(root, path === '/' ? 'index.html' : path));
    response.writeHead(200, { 'content-type': `${types[extname(path === '/' ? '.html' : path)] ?? 'text/html'}; charset=utf-8`, 'cache-control': 'no-store' });
    response.end(body);
  } catch {
    response.writeHead(404).end('Not found');
  }
}).listen(4880, '127.0.0.1', () => console.log('Bird list: http://127.0.0.1:4880'));
""",
    "src/app.js": """import { page } from './page.js';

const sightings = await (await fetch('data/sightings.json')).json();
document.querySelector('#page').innerHTML = page(sightings);
""",
    "src/page.js": """import { counts } from './sightings.js';

const escape = (text) => String(text).replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

/** The whole page as HTML. */
export function page(sightings) {
  const birds = counts(sightings).map(({ bird, count }) => `<li><span>${escape(bird)}</span><span>${count}</span></li>`);
  const seen = sightings.map(({ bird, place, date }) => `<li><span>${escape(bird)}<br><small>${escape(place)}</small></span><time>${escape(date)}</time></li>`);
  return `<h1>Bird list</h1>
<h2>Birds</h2>
<ul class="birds">${birds.join('')}</ul>
<h2>Sightings</h2>
<ul class="sightings">${seen.join('')}</ul>`;
}
""",
    "src/sightings.js": """/** How often each bird was seen, most often first: [{ bird, count }]. */
export function counts(sightings) {
  const seen = new Map();
  for (const { bird } of sightings) seen.set(bird, (seen.get(bird) ?? 0) + 1);
  return [...seen].map(([bird, count]) => ({ bird, count })).sort((a, b) => b.count - a.count || a.bird.localeCompare(b.bird));
}
""",
    "style.css": """:root { color-scheme: light dark; }
body { margin: 0; font: 16px/1.5 -apple-system, system-ui, sans-serif; }
main { max-width: 40rem; margin: 0 auto; padding: 2rem 1rem 4rem; }
h1 { margin: 0 0 1.5rem; }
h2 { margin: 2rem 0 .5rem; font-size: 1.125rem; }
ul { margin: 0; padding: 0; list-style: none; }
li { display: flex; justify-content: space-between; gap: 1rem; padding: .5rem 0; border-bottom: 1px solid color-mix(in srgb, currentColor 15%, transparent); }
small { opacity: .7; }
""",
    "tests/page.test.js": """import { test } from 'node:test';
import assert from 'node:assert/strict';
import { readFile } from 'node:fs/promises';
import { page } from '../src/page.js';

const sightings = JSON.parse(await readFile(new URL('../data/sightings.json', import.meta.url)));

test('every sighting is on the page', () => {
  assert.equal(page(sightings).match(/<time>/g).length, sightings.length);
});

test('a name with HTML in it is shown as text', () => {
  assert.ok(page([{ bird: '<b>Wren</b>', place: 'Mill Pond', date: '2026-11-02' }]).includes('&#60;b&#62;Wren'));
});
""",
    "tests/sightings.test.js": """import { test } from 'node:test';
import assert from 'node:assert/strict';
import { counts } from '../src/sightings.js';

test('counts each bird, most often first', () => {
  const found = counts([{ bird: 'Wren' }, { bird: 'Robin' }, { bird: 'Robin' }]);
  assert.deepEqual(found, [{ bird: 'Robin', count: 2 }, { bird: 'Wren', count: 1 }]);
});

test('birds seen equally often are in alphabetical order', () => {
  assert.deepEqual(counts([{ bird: 'Wren' }, { bird: 'Dunnock' }]).map((b) => b.bird), ['Dunnock', 'Wren']);
});
""",
    ".pushboat/check.md": """# The check

Before a merge: `npm test`
""",
}
ISSUES = (
    ("Show the newest sighting first", """### Goal

The Sightings list shows the newest sighting at the top.

### Done when

The rows are in date order with the latest date first. `npm test` passes, with a new test for this.

### Where

src/sightings.js and src/page.js

### How to check

npm test
"""),
    ("Count robin and Robin as the same bird", """### Goal

A bird is counted once, however its name is typed.

### Done when

The Birds list shows Robin with 4, and there is no separate row for robin. `npm test` passes, with a new test for this.

### Where

src/sightings.js

### How to check

npm test
"""),
    ("Write dates the way people read them", """### Goal

Dates in the Sightings list are easy to read.

### Done when

2026-12-12 is shown as Dec 12, 2026, and every row follows the same form, whatever time zone the Mac is in. `npm test` passes, with a new test for this.

### Where

src/page.js

### How to check

npm test
"""),
    ("Search the sightings by bird name", """### Goal

A person can find a bird in the Sightings list by typing part of its name.

### Done when

There is a search box above the list. Typing owl leaves only the Barn Owl and the Tawny Owl, and clearing the box brings every row back. `npm test` passes, with a new test for this.

### Where

src/page.js, src/app.js and src/sightings.js

### How to check

npm test
"""),
)
