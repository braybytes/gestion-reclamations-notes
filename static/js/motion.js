/* Sable motion layer (GSAP, self-hosted). Subtle, short, transform/opacity only.
   Everything is skipped when the user prefers reduced motion. */
(function () {
  "use strict";

  var root = document.documentElement;
  var gsap = window.gsap;
  if (!gsap) {
    root.classList.remove("motion"); // never leave content hidden
    return;
  }

  gsap.defaults({ duration: 0.45, ease: "power2.out" });

  var ROWS = ".table tbody tr, main li.border-b";
  var NOTICES = ".status-ok, .status-error, .status-info";

  function rows(scope) {
    // Elements with their own choreography (data-motion-item) are left out: two
    // from() tweens on the same element would cancel each other.
    return Array.prototype.filter
      .call(scope.querySelectorAll(ROWS), function (el) {
        return !el.closest("[data-motion='login']");
      })
      .slice(0, 40);
  }

  function ringBell(link, strong) {
    var bell = link && link.querySelector("[data-icon='bell']");
    if (!bell) return;
    gsap.fromTo(
      bell,
      { rotation: 0 },
      {
        keyframes: strong ? { rotation: [0, 16, -13, 9, -5, 2, 0] } : { rotation: [0, 10, -6, 0] },
        duration: strong ? 0.9 : 0.5,
        ease: "sine.inOut",
        transformOrigin: "50% 10%",
        overwrite: "auto",
      }
    );
  }

  function loginEntrance(tl, login) {
    var panelItems = login.querySelectorAll("[data-motion='login-panel'] [data-motion-item]");
    var formItems = login.querySelectorAll("[data-motion='login-form'] [data-motion-item]");
    tl.set(login, { autoAlpha: 1 }, 0);
    tl.from(panelItems, { autoAlpha: 0, x: -18, duration: 0.5, stagger: 0.08, clearProps: "transform" }, 0.05);
    tl.from(login.querySelector("[data-motion='rule']"), { scaleX: 0, duration: 0.7, ease: "power3.out" }, 0.25);
    tl.from(login.querySelector("[data-motion='login-form']"), { autoAlpha: 0, y: 18, duration: 0.55, clearProps: "transform" }, 0.15);
    tl.from(formItems, { autoAlpha: 0, y: 8, duration: 0.35, stagger: 0.06, clearProps: "transform" }, 0.35);
    var error = login.querySelector("[data-motion='login-error']");
    if (error) {
      tl.fromTo(error, { x: -10 }, { x: 0, duration: 0.7, ease: "elastic.out(1, 0.3)", clearProps: "transform" }, 0.4);
    }
    // Help entries appear as they scroll into view.
    var helpItems = login.querySelectorAll("[data-motion='login-help'] [data-motion-item]");
    if (helpItems.length && "IntersectionObserver" in window) {
      gsap.set(helpItems, { autoAlpha: 0, y: 12 });
      var observer = new IntersectionObserver(
        function (entries) {
          var visible = entries.filter(function (e) { return e.isIntersecting; }).map(function (e) { return e.target; });
          if (!visible.length) return;
          visible.forEach(function (el) { observer.unobserve(el); });
          gsap.to(visible, { autoAlpha: 1, y: 0, duration: 0.45, stagger: 0.08, clearProps: "transform" });
        },
        { rootMargin: "0px 0px -10% 0px" }
      );
      helpItems.forEach(function (el) { observer.observe(el); });
      return observer;
    }
    return null;
  }

  function entrance() {
    var tl = gsap.timeline();
    var login = document.querySelector("[data-motion='login']");
    var blocks = Array.prototype.filter.call(document.querySelectorAll("main > *"), function (el) {
      return el !== login;
    });
    var nav = document.querySelectorAll(".js-reveal");
    tl.fromTo(
      nav,
      { autoAlpha: 0, x: -8 },
      { autoAlpha: 1, x: 0, duration: 0.35, clearProps: "transform" },
      0
    );
    tl.fromTo(
      blocks,
      { autoAlpha: 0, y: 12 },
      { autoAlpha: 1, y: 0, stagger: 0.07, clearProps: "transform" },
      0.05
    );
    if (login) {
      tl.observer = loginEntrance(tl, login);
    }
    var lines = rows(document);
    if (lines.length) {
      tl.from(
        lines,
        { autoAlpha: 0, y: 6, duration: 0.3, stagger: { amount: Math.min(0.45, lines.length * 0.03) }, clearProps: "all" },
        "-=0.3"
      );
    }
    return tl;
  }

  function swapped(elt) {
    // Fresh HTMX content: the new block fades in, then its rows.
    var tl = gsap.timeline();
    tl.from(elt, { autoAlpha: 0, y: 6, duration: 0.3, clearProps: "all" });
    var lines = rows(elt);
    if (lines.length) {
      tl.from(lines, { autoAlpha: 0, y: 4, duration: 0.25, stagger: { amount: Math.min(0.3, lines.length * 0.02) }, clearProps: "all" }, "-=0.15");
    }
    var notices = elt.querySelectorAll(NOTICES);
    if (notices.length) {
      tl.from(notices, { autoAlpha: 0, x: -10, duration: 0.35, clearProps: "all" }, 0.1);
    }
  }

  var mm = gsap.matchMedia();
  mm.add("(prefers-reduced-motion: no-preference)", function () {
    var controller = new AbortController();
    var on = function (target, type, fn, capture) {
      target.addEventListener(type, fn, { signal: controller.signal, capture: !!capture });
    };
    var ready = false;
    var lastCount = (document.getElementById("notifications-status") || {}).textContent;

    var intro = entrance();
    intro.eventCallback("onComplete", function () {
      ready = true;
    });

    // Bell: rings once on load when there are unread notifications, swings on hover.
    var bellLink = document.querySelector("[data-motion='bell']");
    if (bellLink && /\(\d+\)/.test(bellLink.textContent)) {
      gsap.delayedCall(0.8, ringBell, [bellLink, true]);
    }
    on(document, "pointerover", function (event) {
      var link = event.target.closest && event.target.closest("[data-motion='bell']");
      if (link && !link.contains(event.relatedTarget)) ringBell(link, false);
    });
    gsap.from(document.querySelectorAll("main " + NOTICES), { x: -10, duration: 0.5, delay: 0.2, clearProps: "transform" });

    // HTMX swaps (filters, action panel, notification counter).
    on(document.body, "htmx:load", function (event) {
      var elt = event.detail && event.detail.elt;
      if (!elt || !ready || elt === document.body) return;
      var counter = elt.closest && elt.closest("#notifications-status");
      if (counter) {
        if (counter.textContent !== lastCount) {
          lastCount = counter.textContent;
          gsap.fromTo(elt, { y: -5 }, { y: 0, duration: 0.6, ease: "back.out(3)", clearProps: "transform" });
          ringBell(elt, true);
        }
        return;
      }
      swapped(elt);
    });

    // User menu (<details>): short drop-down.
    on(document, "toggle", function (event) {
      var details = event.target;
      if (!details.open || details.tagName !== "DETAILS") return;
      var menu = details.querySelector("[data-motion='menu']");
      if (menu) gsap.fromTo(menu, { autoAlpha: 0, y: -6 }, { autoAlpha: 1, y: 0, duration: 0.2, clearProps: "transform" });
    }, true);

    // Theme and language icons react to hover and click.
    document.querySelectorAll("[data-motion='theme'], [data-motion='lang']").forEach(function (button) {
      var icon = button.querySelector(".icon");
      var isTheme = button.dataset.motion === "theme";
      on(button, "pointerenter", function () {
        gsap.to(icon, { rotation: isTheme ? 45 : 20, duration: 0.4, ease: "back.out(2)", overwrite: "auto" });
      });
      on(button, "pointerleave", function () {
        gsap.to(icon, { rotation: 0, duration: 0.35, overwrite: "auto" });
      });
      on(button, "click", function () {
        gsap.to(icon, { rotation: "+=180", scale: 0.8, duration: 0.25, ease: "power2.in", overwrite: "auto" });
      });
    });

    // Tactile press on buttons.
    on(document, "pointerdown", function (event) {
      var btn = event.target.closest && event.target.closest(".btn-primary, .btn-secondary, .btn-danger");
      if (btn) gsap.to(btn, { scale: 0.97, duration: 0.1, overwrite: "auto" });
    });
    on(document, "pointerup", function () {
      gsap.to(".btn-primary, .btn-secondary, .btn-danger", { scale: 1, duration: 0.2, overwrite: "auto", clearProps: "transform" });
    });

    return function () {
      controller.abort();
      if (intro.observer) intro.observer.disconnect();
    };
  });
})();
