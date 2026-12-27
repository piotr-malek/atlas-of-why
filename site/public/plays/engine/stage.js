export const calm = matchMedia('(prefers-reduced-motion: reduce)');
export const mix = (a, b, t) => a.map((v, i) => Math.round(v + (b[i] - v) * Math.max(0, Math.min(1, t))));
export const rgb = (c, a = 1) => `rgb(${c[0]} ${c[1]} ${c[2]} / ${a})`;

export function el(tag, props = {}, ...kids) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) k.startsWith('aria') || k === 'role' ? node.setAttribute(k, v) : (node[k] = v);
  node.append(...kids);
  return node;
}

/** Sizes a canvas for the screen and runs draw(ctx, w, h, seconds) only while it is visible. */
export function stage(canvas, heightFor, draw) {
  const ctx = canvas.getContext('2d');
  let w = 0, h = 0, last = 0, frame = 0, seen = false;
  const paint = (now) => {
    frame = 0;
    const dt = Math.min(0.05, (now - last) / 1000 || 0);
    last = now;
    if (w) draw(ctx, w, h, calm.matches ? 0 : dt);
    if (seen && !calm.matches) ask();
  };
  const ask = () => (frame ||= requestAnimationFrame(paint));
  const size = new ResizeObserver(([e]) => {
    const dpr = Math.min(2, devicePixelRatio || 1);
    w = Math.round(e.contentRect.width);
    h = heightFor(w);
    canvas.style.height = `${h}px`;
    canvas.width = w * dpr;
    canvas.height = h * dpr;
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    canvas.dispatchEvent(new Event('resized'));
    ask();
  });
  const eye = new IntersectionObserver(([e]) => { seen = e.isIntersecting; if (seen) ask(); });
  size.observe(canvas);
  eye.observe(canvas);
  return { ask, stop: () => { size.disconnect(); eye.disconnect(); cancelAnimationFrame(frame); } };
}
