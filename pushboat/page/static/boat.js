/* The loading screen: the logo, small, in one color. The front container leaves, the one behind takes its place, and a new
one is loaded. It plays at least twice, holds until the page is ready, stops with the logo whole, and the page fades in. */
PB.boat = (() => {
  const DELAY = 200, LOOP = 1100, LEAST = 2, MOST = 15000, wait = (ms) => new Promise((ok) => setTimeout(ok, ms));
  const box = (name, x) => `<rect data-p="${name}" x="${x}" y="12.6" width="7.2" height="6" rx="1"${name === 'next' ? ' opacity="0"' : ''}></rect>`;
  const draw = `<svg class="sea-svg" viewBox="0 0 34 24" fill="var(--ink)" aria-hidden="true"><rect x="4.5" y="1.5" width="2.6" height="4.2" rx=".8"></rect><rect x="3" y="5" width="8" height="6.6" rx="1.4"></rect><path d="M1 12.6h14.4v6H4.6A3.6 3.6 0 0 1 1 15z"></path>${box('next', 17)}${box('back', 17)}${box('front', 25.8)}<rect x="1" y="21" width="32" height="1.6" rx=".8"></rect></svg>`;
  const at = (x, y) => `translate(${x}px,${y}px)`, SLIDE = 'cubic-bezier(.45,0,.35,1)', SETTLE = 'cubic-bezier(.2,.7,.3,1)';
  const moves = {
    front: [{ transform: at(0, 0), opacity: 1, easing: SLIDE }, { transform: at(8, 0), opacity: 0, offset: .46 }, { transform: at(8, 0), opacity: 0 }],
    back: [{ transform: at(0, 0) }, { transform: at(0, 0), offset: .16, easing: SLIDE }, { transform: at(8.8, 0), offset: .62 }, { transform: at(8.8, 0) }],
    next: [{ transform: at(0, -5), opacity: 0 }, { transform: at(0, -5), opacity: 0, offset: .5, easing: SETTLE }, { transform: at(0, 0), opacity: 1, offset: .94 }, { transform: at(0, 0), opacity: 1 }],
  };
  /* ready: a promise. open: draws the page under the boat, just before it shows */
  const cover = async ({ ready, open, least = LEAST }) => {
    const sea = document.createElement('div'), still = matchMedia('(prefers-reduced-motion: reduce)').matches;
    sea.className = 'sea p'; sea.setAttribute('role', 'status'); sea.setAttribute('aria-label', 'Opening Pushboat');
    sea.innerHTML = `<div class="sea-at">${draw}</div>`;
    document.body.append(sea);
    sea.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 240, easing: 'ease-out' });
    const runs = still ? [] : Object.entries(moves).map(([n, frames]) => sea.querySelector(`[data-p=${n}]`).animate(frames, { duration: LOOP, delay: DELAY, iterations: Infinity }));
    await Promise.all([wait(DELAY + LOOP * least - 60), Promise.race([ready, wait(MOST)])]);
    if (runs.length) await wait(LOOP - ((runs[0].currentTime - DELAY) % LOOP));
    runs.forEach((a) => a.cancel());
    open();
    await new Promise((ok) => requestAnimationFrame(() => requestAnimationFrame(ok)));
    await sea.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 420, easing: 'ease-in-out', fill: 'forwards' }).finished;
    sea.remove();
  };
  return cover;
})();
