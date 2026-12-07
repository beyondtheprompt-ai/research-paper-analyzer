(() => {
  "use strict";
  const scroller = document.getElementById("reader-workspace");
  const sequence = document.querySelector("[data-cinematic]");
  if (!scroller || !sequence || typeof matchMedia !== "function") return;

  const camera = sequence.querySelector(".cine-camera");
  const counter = sequence.querySelector("[data-cine-counter]");
  const motion = matchMedia("(min-width:960px) and (min-height:650px) and (pointer:fine) and (prefers-reduced-motion:no-preference)");
  let visible = true;
  let frame = 0;
  let last = -1;

  const clamp = value => Math.max(0, Math.min(1, value));
  const phase = (progress, start, end) => {
    const t = clamp((progress - start) / (end - start));
    return t * t * (3 - 2 * t);
  };

  function render() {
    frame = 0;
    if (!motion.matches || !visible || !sequence.getClientRects().length) return;
    const start = sequence.getBoundingClientRect().top - scroller.getBoundingClientRect().top;
    const length = Math.max(1, sequence.offsetHeight - camera.offsetHeight);
    const progress = clamp(-start / length);
    const chapter = Math.min(3, 1 + Math.floor(progress * 3));
    camera.style.setProperty("--cine-p", progress.toFixed(4));
    // Stagger discovery, the source-page focus, and review; every phase reverses.
    camera.style.setProperty("--cine-separate", phase(progress, 0, .47).toFixed(4));
    camera.style.setProperty("--cine-focus", phase(progress, .14, .71).toFixed(4));
    camera.style.setProperty("--cine-proof", phase(progress, .38, .81).toFixed(4));
    camera.style.setProperty("--cine-review", phase(progress, .78, 1).toFixed(4));
    camera.style.setProperty("--cine-bar", `${Math.round(progress * 100)}%`);
    if (chapter !== last) {
      counter.textContent = `0${chapter} / 03`;
      last = chapter;
    }
  }

  function queue() {
    if (visible && motion.matches && !frame) frame = requestAnimationFrame(render);
  }

  function configure() {
    sequence.classList.toggle("motion-ready", motion.matches);
    if (motion.matches) queue();
    else {
      cancelAnimationFrame(frame);
      frame = 0;
      last = -1;
      counter.textContent = "01 / 03";
      for (const name of ["p", "bar", "separate", "focus", "proof", "review"]) {
        camera.style.removeProperty(`--cine-${name}`);
      }
    }
  }

  scroller.addEventListener("scroll", queue, { passive: true });
  addEventListener("resize", queue, { passive: true });
  if (motion.addEventListener) motion.addEventListener("change", configure);
  if ("IntersectionObserver" in window) {
    new IntersectionObserver(([entry]) => {
      visible = entry.isIntersecting;
      if (visible) queue();
    }, { root: scroller, rootMargin: "120px 0px" }).observe(sequence);
  }
  configure();
})();
