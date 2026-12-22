/* Runs before the first paint, so nothing starts one way and jumps to another. Color, look and text size are already in
the page's first tag. Whether the sidebar is open belongs to this screen, so this browser keeps it. The demo has no program
to remember a choice, so it keeps its three here too. Storage can be refused, and then the page starts as it was served. */
(() => {
  const root = document.documentElement, kept = (name) => { try { return localStorage.getItem(name); } catch (e) { return null; } };
  if (kept('pushboat-side') === 'closed') root.dataset.side = 'closed';
  const [color, look, text] = (kept('pushboat-demo') || '').split(' ');
  if (text) Object.assign(root.dataset, { color, look, text });
})();
