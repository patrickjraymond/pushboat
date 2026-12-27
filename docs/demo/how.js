/* <how-it-works>: three issues are chosen, worked on, and go in. It has a shadow tree, so the app's own painting leaves it
alone. Drawn with the app's colors; it starts over by itself and stands still when motion is reduced. */
customElements.define('how-it-works', class extends HTMLElement {
  connectedCallback() {
    if (this.shadowRoot) { this.live = true; this.run(); return; }
    const root = this.attachShadow({ mode: 'open' });
    const row = (n, t) => `<div class="row" data-n="${n}"><i class="box"></i><span>${t}</span></div>`;
    const lane = (n) => `<div class="track" data-l="${n}"><b class="w"></b><b class="c"></b><b class="r"></b></div>`;
    root.innerHTML = `<style>
:host{display:block;color:var(--tx)}*{box-sizing:border-box}
.on{display:grid;grid-template-columns:minmax(0,1.05fr) minmax(0,1.25fr) minmax(0,.9fr);gap:0 clamp(16px,4cqw,44px);align-items:start}
h3{margin:0 0 2px;color:var(--ink);font:500 var(--m)/1.4 inherit;font-family:inherit}p{margin:0 0 12px;color:var(--mu);font-size:var(--xs);line-height:1.45;text-wrap:pretty}
.stage{display:grid;gap:8px;height:124px;align-content:start}
.col{min-width:0;opacity:.45;transition:opacity .3s}.col.now{opacity:1}
.row{display:flex;height:36px;align-items:center;gap:10px;padding:0 12px;border:1px solid var(--ln);border-radius:12px;background:var(--bg);color:var(--ink);font-size:var(--xs);white-space:nowrap;overflow:hidden}
.row span{overflow:hidden;text-overflow:ellipsis}
.box{position:relative;width:16px;height:16px;flex:none;border:1.5px solid var(--ln2);border-radius:5px;transition:background .15s,border-color .15s}.box.y{border-color:var(--on);background:var(--on)}
.box.y::after{position:absolute;top:1px;left:4px;width:3.5px;height:7px;border:solid #fff;border-width:0 1.7px 1.7px 0;content:"";transform:rotate(40deg)}
.row.gone{border-style:dashed;color:var(--mu)}
.track{position:relative;display:flex;height:36px;gap:2px;overflow:hidden;border-radius:9px;background:var(--hv)}.track b{height:100%;width:0;border-radius:7px}
.w{background:var(--c1)}.r{background:var(--c2)}.c{background:var(--c3)}
.key{display:flex;flex-wrap:wrap;gap:4px 14px;padding-top:2px;font-size:var(--xs)}.key span{display:flex;align-items:center;gap:6px}.key i{width:9px;height:9px;border-radius:3px}
.in{display:flex;height:36px;align-items:center;gap:10px;padding:0 12px;border-radius:12px;background:var(--soft);color:var(--ink);font-size:var(--xs);white-space:nowrap;overflow:hidden;opacity:0}.in span{overflow:hidden;text-overflow:ellipsis}
.dia{width:8px;height:8px;flex:none;border-radius:2px;background:var(--link);transform:rotate(45deg)}
.fly{position:absolute;z-index:2;margin:0;pointer-events:none;border-color:var(--on);background:var(--soft)}.wrap{position:relative;container:how/inline-size}
@container how (max-width:560px){.on{grid-template-columns:minmax(0,1fr);gap:16px}.stage{height:auto}.track,.row,.in{height:32px}p{margin-bottom:8px}}
</style><div class="wrap" role="img" aria-label="You choose issues. Agents write, test and review each one. You say yes, and the change goes into your project."><div class="on" aria-hidden="true">
<div class="col"><h3>1. You choose</h3><p>Mark the issues that you want.</p><div class="stage">${row(1, 'Newest bird on top')}${row(2, 'Bigger text')}${row(3, 'Find a bird by name')}</div></div>
<div class="col"><h3>2. Agents work</h3><p>Each issue gets its own lane.</p><div class="stage">${lane(1)}${lane(2)}<div class="key"><span><i class="w"></i>Write</span><span><i class="c"></i>Test</span><span><i class="r"></i>Review</span></div></div></div>
<div class="col"><h3>3. You say yes</h3><p>The change goes into your project.</p><div class="stage"><div class="in"><i class="dia"></i><span>Newest bird on top</span></div><div class="in"><i class="dia"></i><span>Bigger text</span></div></div></div>
</div></div>`;
    this.live = true;
    this.run();
  }
  disconnectedCallback() { this.live = false; this.turn = (this.turn || 0) + 1; }
  async run() {
    const turn = this.turn = (this.turn || 0) + 1, root = this.shadowRoot, all = (s) => [...root.querySelectorAll(s)], on = () => this.live && turn === this.turn;
    const wait = (ms) => new Promise((ok) => setTimeout(ok, ms)), cols = all('.col'), rows = all('.row'), tracks = all('.track'), ins = all('.in'), wrap = root.querySelector('.wrap');
    const now = (n) => cols.forEach((c, i) => c.classList.toggle('now', n === i || n === 'all'));
    const share = { w: 48, c: 18, r: 32 };
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) {
      now('all'); rows.slice(0, 2).forEach((r) => r.firstChild.classList.add('y')); ins.forEach((x) => { x.style.opacity = 1; });
      all('.track b').forEach((b) => { b.style.width = share[b.className] + '%'; });
      return;
    }
    const fly = async (from, to, clone) => {
      const w = wrap.getBoundingClientRect(), a = from.getBoundingClientRect(), z = to.getBoundingClientRect(), f = clone.cloneNode(true);
      f.classList.add('fly'); f.classList.remove('gone');
      Object.assign(f.style, { left: a.left - w.left + 'px', top: a.top - w.top + 'px', width: a.width + 'px' });
      wrap.append(f);
      await f.animate([{ transform: 'none', opacity: 1 }, { transform: `translate(${z.left - a.left}px,${z.top - a.top}px)`, opacity: 1, offset: .82 }, { transform: `translate(${z.left - a.left}px,${z.top - a.top}px)`, opacity: 0 }], { duration: 620, easing: 'cubic-bezier(.5,0,.2,1)' }).finished;
      f.remove();
    };
    while (on()) {
      all('.fly').forEach((x) => x.remove()); all('.box').forEach((x) => x.classList.remove('y')); rows.forEach((x) => x.classList.remove('gone'));
      all('.track b').forEach((x) => { x.getAnimations().forEach((a) => a.cancel()); }); ins.forEach((x) => { x.getAnimations().forEach((a) => a.cancel()); });
      now(0); await wait(900); if (!on()) return;
      rows[0].firstChild.classList.add('y'); await wait(420); rows[1].firstChild.classList.add('y'); await wait(650); if (!on()) return;
      now(1);
      const works = [0, 1].map(async (i) => {
        await wait(i * 140); rows[i].classList.add('gone'); await fly(rows[i], tracks[i], rows[i]);
        for (const [k, ms] of [['w', 1300 + i * 350], ['c', 560], ['r', 900]]) {
          if (!on()) return;
          await tracks[i].querySelector('.' + k).animate([{ width: 0 }, { width: share[k] + '%' }], { duration: ms, easing: 'linear', fill: 'forwards' }).finished.catch(() => {});
        }
      });
      await Promise.all(works); if (!on()) return;
      await wait(250); now(2);
      for (const i of [0, 1]) { if (!on()) return; await ins[i].animate([{ opacity: 0, transform: 'translateX(-14px)' }, { opacity: 1, transform: 'none' }], { duration: 420, easing: 'cubic-bezier(.22,1,.36,1)', fill: 'forwards' }).finished.catch(() => {}); await wait(260); }
      await wait(1900);
    }
  }
});
