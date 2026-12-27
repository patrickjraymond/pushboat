/* The phone on the front page. It is the app's own Usage page with a made-up project, and this script taps and scrolls it.
   It moves only while it is on the screen, and not at all for a person who asked for less motion. If anything goes wrong,
   the picture under it stays. It takes no focus and saves nothing. */
(() => {
  if (window === top) return location.replace('index.html');
  if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
  const W = 402, H = 812, nap = (ms) => new Promise((ok) => setTimeout(ok, ms)), frame = window.frameElement;
  HTMLElement.prototype.focus = Element.prototype.scrollIntoView = () => {}; // either one would move the page around the phone
  document.head.insertAdjacentHTML('beforeend', `<style>
.dm { display: none !important } .p nav { padding-bottom: 30px !important } *, * > * { scrollbar-width: none }
#tap { position: fixed; z-index: 9999; left: 0; top: 0; width: 46px; height: 46px; margin: -23px; border-radius: 50%; background: rgb(128 134 142 / .38); opacity: 0; scale: 1.5; transition: opacity .16s, scale .16s } #tap.on { opacity: 1; scale: 1 }
#home { position: fixed; z-index: 9998; left: 50%; bottom: 8px; width: 144px; height: 5px; border-radius: 3px; background: light-dark(#171717, #efefef); translate: -50% }</style>`);
  let seen = false;
  new IntersectionObserver((e) => { seen = e.at(-1).isIntersecting; }, { threshold: 0.2 }).observe(document.documentElement);
  const rest = async (ms) => { await nap(ms); while (!seen || document.hidden) await nap(200); };
  const box = () => [...document.querySelectorAll('.lay, main, body')].find((e) => e.scrollHeight > e.clientHeight + 40 && /auto|scroll/.test(getComputedStyle(e).overflowY));
  const named = (t) => { const e = [...document.querySelectorAll('button, h2')].find((x) => x.offsetParent && (x.innerText.trim().startsWith(t) || x.ariaLabel === t)); if (!e) throw new Error('not on the page: ' + t); return e; };
  const glide = (to, ms) => new Promise((ok) => {
    const b = box(), from = b.scrollTop, began = performance.now(), end = Math.max(0, Math.min(to, b.scrollHeight - b.clientHeight));
    const step = (now) => { const k = Math.min(1, Math.max(0, (now - began) / ms)), eased = k < 0.5 ? 4 * k ** 3 : 1 - (2 - 2 * k) ** 3 / 2; b.scrollTop = from + (end - from) * eased; if (k < 1) requestAnimationFrame(step); else ok(); };
    requestAnimationFrame(step);
  });
  const show = async (t, ms, after) => { await glide(box().scrollTop + named(t).getBoundingClientRect().top - 96, ms); await rest(after); };
  const tap = async (t, after) => {
    const e = named(t), r = e.getBoundingClientRect(), dot = document.getElementById('tap');
    if (r.top < 0 || r.bottom > H) throw new Error('not on the screen: ' + t);
    dot.style.translate = `${r.x + Math.min(r.width / 2, 70)}px ${r.y + r.height / 2}px`; dot.classList.add('on'); await nap(220); e.click(); await nap(160); dot.classList.remove('on'); await rest(after);
  };
  const tour = async () => {
    await rest(1600); await tap('12 h', 1500); await show('Tokens', 900, 500); await tap('By model', 1500); await tap('By kind', 1700);
    await show('Long runs', 1300, 1000); await show('Biggest chats', 1000, 500); await tap('Design offline maps', 2600); await tap('Close', 700);
    await show('By model and job', 1300, 1300); await glide(0, 1500); await rest(900);
  };
  const begin = async () => {
    for (let i = 0; i < 150 && !(typeof PB !== 'undefined' && PB.state && box()); i++) await nap(100);
    for (const id of ['tap', 'home']) document.body.insertAdjacentHTML('beforeend', `<i id="${id}"></i>`);
    await document.fonts.ready; await rest(300);
    try {
      for (;;) { frame.classList.add('on'); await tour(); frame.classList.remove('on'); await nap(600); named('3 h').click(); await nap(200); named('By job').click(); box().scrollTop = 0; await nap(700); }
    } catch (e) { console.info('The phone stands still.', e.message); frame.classList.remove('on'); }
  };
  if (document.readyState === 'complete') begin(); else addEventListener('load', begin);
})();
