/* Loaded synchronously in <head>: flags the page for GSAP entrance animations
   before first paint, unless the user prefers reduced motion. */
if (window.matchMedia && !window.matchMedia("(prefers-reduced-motion: reduce)").matches) {
  document.documentElement.classList.add("motion");
}
