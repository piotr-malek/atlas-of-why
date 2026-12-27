// <why-play play="mountain">: loads its play when it comes near the screen. The light DOM is the no-JavaScript fallback.
class WhyPlay extends HTMLElement {
  connectedCallback() {
    if (this.started) return;
    this.watch = new IntersectionObserver(
      async ([entry]) => {
        if (!entry.isIntersecting || this.started) return;
        this.started = true;
        this.watch.disconnect();
        try {
          const { mount } = await import(`../plays/${this.getAttribute('play')}/view.js${new URL(import.meta.url).search}`);
          const root = document.createElement('div');
          const style = document.createElement('style');
          style.textContent = CSS;
          this.stop = await mount(root, this);
          this.attachShadow({ mode: 'open' }).append(style, root);
          this.dispatchEvent(new CustomEvent('play-ready', { bubbles: true }));
        } catch (error) {
          console.error(error); // the fallback picture stays visible
        }
      },
      { rootMargin: '300px' },
    );
    this.watch.observe(this);
  }
  disconnectedCallback() {
    this.watch?.disconnect();
    this.stop?.();
  }
}

const CSS = `
:host { display: block; }
* { box-sizing: border-box; }
.play { border: 1px solid var(--line, #dde4e0); border-radius: 14px; overflow: hidden; background: #fff; color: var(--ink, #16221f); font-family: Inter, system-ui, sans-serif; line-height: 1.5; }
.head { padding: 1rem 1.1rem 0.75rem; }
.kicker { margin: 0; font: 400 0.75rem/1.4 var(--mono, monospace); letter-spacing: .04em; text-transform: uppercase; color: var(--accent, #0f6b5c); }
h3 { margin: .15rem 0 0; font: 700 1.35rem/1.2 var(--display, system-ui); }
.task { margin: 0; padding: 0 1.1rem .9rem; font-size: 1.0625rem; min-height: calc(1.5em + .9rem); }
@media (max-width: 480px) { .task { font-size: 1rem; min-height: calc(4.5em + .9rem); } }
.trip { display: flex; align-items: center; gap: .9rem; padding: .8rem 1.1rem 0; } .trip button { min-width: 7.2rem; } input[type=range] { flex: 1; min-width: 0; height: 44px; margin: 0; accent-color: var(--accent, #0f6b5c); cursor: pointer; }
.tabs, .tools { display: flex; flex-wrap: wrap; gap: .4rem; padding: 0 1.1rem .8rem; }
.tools { padding: .8rem 1.1rem 0; }
button { font: 600 .875rem/1.2 Inter, system-ui, sans-serif; min-height: 44px; padding: .5rem .75rem; border-radius: 999px; border: 1px solid var(--accent, #0f6b5c); background: #fff; color: var(--accent, #0f6b5c); cursor: pointer; }
@media (max-width: 480px) { .tabs { gap: .25rem; padding-inline: .7rem; } .tabs button { padding-inline: .5rem; font-size: .8125rem; } }
button:hover { background: var(--soft, #e3f1ec); }
button[aria-pressed=true], button.main { background: var(--accent, #0f6b5c); color: #fff; }
button[disabled] { opacity: .45; cursor: default; }
:focus-visible { outline: 3px solid var(--pin, #e0892b); outline-offset: 2px; }
canvas { display: block; width: 100%; touch-action: pan-y; }
canvas.live { cursor: ns-resize; touch-action: none; }
.stage { position: relative; }
.result { margin: 0; padding: .8rem 1.1rem 0; min-height: 4.2em; }
.result b { font-variant-numeric: tabular-nums; }
.warn { color: var(--unknown-ink, #7a2a08); }
details { margin: .9rem 1.1rem 1.1rem; font-size: .9rem; }
summary { cursor: pointer; font-weight: 600; color: var(--accent, #0f6b5c); padding: .35rem 0; }
details p, details ul { margin: .5rem 0; } details ul { padding-left: 1.2rem; }
a { color: var(--accent, #0f6b5c); }
.said { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); white-space: nowrap; }
`;

customElements.get('why-play') ?? customElements.define('why-play', WhyPlay);
