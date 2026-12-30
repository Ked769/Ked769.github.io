// Small enhancements. The site works without any of this.
(function () {
  var root = document.documentElement;
  var reduce = matchMedia("(prefers-reduced-motion: reduce)").matches;

  // Theme toggle, remembered across visits
  var toggle = document.querySelector("[data-theme-toggle]");
  if (toggle) toggle.addEventListener("click", function () {
    var next = root.dataset.theme === "light" ? "dark" : "light";
    root.classList.add("theme-anim");
    root.dataset.theme = next;
    try { localStorage.setItem("theme", next); } catch (e) {}
    setTimeout(function () { root.classList.remove("theme-anim"); }, 450);
  });

  // Intro: shown once per session on the home page, any key or click skips it
  var overlay = document.querySelector(".intro-overlay");
  if (overlay && root.classList.contains("intro")) {
    try { sessionStorage.setItem("seen", "1"); } catch (e) {}
    var skip = function () { root.classList.add("intro-skipped"); root.classList.remove("intro"); };
    overlay.addEventListener("click", skip);
    addEventListener("keydown", skip, { once: true });
    setTimeout(function () { root.classList.remove("intro"); }, 2900);
  }

  // Header gets a hairline once the page scrolls, plus a reading progress bar
  var header = document.querySelector(".site-header");
  var bar = document.querySelector(".progress");
  function onScroll() {
    var y = scrollY, max = document.documentElement.scrollHeight - innerHeight;
    if (header) header.classList.toggle("scrolled", y > 8);
    if (bar) bar.style.transform = "scaleX(" + (max > 0 ? Math.min(1, y / max) : 0) + ")";
  }
  addEventListener("scroll", onScroll, { passive: true });
  onScroll();

  // Reveal on scroll; heatmaps and bars start when they come into view
  var targets = document.querySelectorAll(".reveal, .heat, .bars");
  if ("IntersectionObserver" in window && !reduce) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) {
        if (!e.isIntersecting) return;
        e.target.classList.add("in");
        io.unobserve(e.target);
      });
    }, { threshold: .15, rootMargin: "0px 0px -6% 0px" });
    targets.forEach(function (t) { io.observe(t); });
  } else {
    targets.forEach(function (t) { t.classList.add("in"); });
  }

  // Numbers count up when they appear
  var counters = document.querySelectorAll("[data-count]");
  function run(el) {
    var end = parseInt(el.dataset.count, 10), start = performance.now(), dur = 1100;
    (function tick(now) {
      var p = Math.min(1, (now - start) / dur), eased = 1 - Math.pow(1 - p, 3);
      el.textContent = Math.round(end * eased);
      if (p < 1) requestAnimationFrame(tick);
    })(start);
  }
  if ("IntersectionObserver" in window && !reduce) {
    var co = new IntersectionObserver(function (entries) {
      entries.forEach(function (e) { if (e.isIntersecting) { run(e.target); co.unobserve(e.target); } });
    }, { threshold: .6 });
    counters.forEach(function (c) { c.textContent = "0"; co.observe(c); });
  }

  // Soft light that follows the pointer: hero background and cards
  var hero = document.querySelector(".hero");
  if (hero && !reduce) hero.addEventListener("pointermove", function (e) {
    var r = hero.getBoundingClientRect();
    hero.style.setProperty("--mx", e.clientX - r.left + "px");
    hero.style.setProperty("--my", e.clientY - r.top + "px");
  });
  document.querySelectorAll(".card").forEach(function (card) {
    card.addEventListener("pointermove", function (e) {
      var r = card.getBoundingClientRect();
      card.style.setProperty("--cx", e.clientX - r.left + "px");
      card.style.setProperty("--cy", e.clientY - r.top + "px");
    });
  });

  // Archive filter chips
  var chips = document.querySelectorAll(".filters button");
  chips.forEach(function (chip) {
    chip.addEventListener("click", function () {
      chips.forEach(function (c) { c.setAttribute("aria-pressed", String(c === chip)); });
      var want = chip.dataset.piece;
      document.querySelectorAll(".list li").forEach(function (li) { li.hidden = want !== "all" && li.dataset.piece !== want; });
      document.querySelectorAll(".month").forEach(function (m) {
        var next = m.nextElementSibling;
        m.hidden = !next || !next.querySelector("li:not([hidden])");
      });
    });
  });
})();
