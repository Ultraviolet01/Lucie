(function () {
  "use strict";
  var doc = document.documentElement;
  var $ = function (s, r) { return (r || document).querySelector(s); };
  var $$ = function (s, r) { return Array.prototype.slice.call((r || document).querySelectorAll(s)); };
  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var visible = function (el) { return el.offsetParent !== null || getComputedStyle(el).position === "fixed"; };
  doc.classList.add("js");

  /* ---------- Mobile menu ---------- */
  var btn = $(".menu-btn"), menu = $("#mobile-menu");
  if (btn && menu) {
    var setMenu = function (open) { menu.hidden = !open; btn.setAttribute("aria-expanded", open ? "true" : "false"); };
    setMenu(false);
    btn.addEventListener("click", function () { setMenu(menu.hidden); });
    menu.addEventListener("click", function (e) { if (e.target.closest("a")) setMenu(false); });
    document.addEventListener("keydown", function (e) { if (e.key === "Escape") setMenu(false); });
  }

  /* ---------- WhatsApp is not live yet ---------- */
  var toast = $(".toast"), toastTimer;
  $$("[data-whatsapp]").forEach(function (a) {
    a.addEventListener("click", function (e) {
      e.preventDefault();
      if (!toast) return;
      toast.hidden = true; void toast.offsetWidth; toast.hidden = false;
      clearTimeout(toastTimer);
      toastTimer = setTimeout(function () { toast.hidden = true; }, 3500);
    });
  });

  /* ---------- Button ripple ---------- */
  $$(".btn").forEach(function (b) {
    b.addEventListener("pointerdown", function (e) {
      if (reduce) return;
      var r = b.getBoundingClientRect(), size = Math.max(r.width, r.height) / 2;
      var s = document.createElement("span");
      s.className = "ripple";
      s.style.cssText = "width:" + size + "px;height:" + size + "px;left:" + (e.clientX - r.left - size / 2) + "px;top:" + (e.clientY - r.top - size / 2) + "px";
      b.appendChild(s);
      setTimeout(function () { s.remove(); }, 650);
    });
  });

  /* ---------- Scroll progress and sticky nav ---------- */
  var bar = document.createElement("div");
  bar.className = "progress";
  document.body.appendChild(bar);
  var wrap = $(".nav-wrap"), ticking = false;
  function onScroll() {
    var max = doc.scrollHeight - window.innerHeight;
    bar.style.transform = "scaleX(" + (max > 0 ? Math.min(1, window.scrollY / max) : 0) + ")";
    if (wrap) wrap.classList.toggle("scrolled", window.scrollY > 90);
    ticking = false;
  }
  window.addEventListener("scroll", function () { if (!ticking) { ticking = true; requestAnimationFrame(onScroll); } }, { passive: true });
  onScroll();

  /* ---------- Active nav link ---------- */
  var links = $$(".nav-links a");
  if ("IntersectionObserver" in window) {
    var secObs = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        links.forEach(function (a) { a.setAttribute("aria-current", a.getAttribute("href") === "#" + en.target.id ? "true" : "false"); });
      });
    }, { rootMargin: "-45% 0px -50% 0px" });
    ["how", "daily", "practice", "faq"].forEach(function (id) { var s = document.getElementById(id); if (s) secObs.observe(s); });
  }

  /* ---------- Reveal on scroll ---------- */
  var plan = [
    [".hero-title", ""], [".hero-sub", ""], [".hero .cta-row", ""], [".hero-note", ""], [".hero .qr-card", "zoom"],
    [".side-left", "from-left"], [".side-right", "from-right"],
    [".eyebrow-plain", ""], [".diff-col", ""], [".chip", ""],
    [".split-text .pill", ""], [".split-text h2", ""], [".split-text .lead", ""], [".step", "from-left"], [".feats li", "from-left"],
    [".split-visual .phone", "zoom"], [".float-card", "zoom"],
    [".journey .pill", ""], [".journey h2", ""], [".stepper", ""], [".phase", ""],
    [".privacy li", ""], [".faq .pill", ""], [".faq h2", ""], [".faq-item", ""],
    [".final .pill", ""], [".final h2", ""], [".final-sub", ""], [".final .cta-row", ""], [".final .qr-card", "zoom"],
    [".footer-inner", ""]
  ];
  var targets = [];
  plan.forEach(function (p) {
    $$(p[0]).forEach(function (el, i) {
      if (el.classList.contains("reveal")) return;
      el.classList.add("reveal");
      if (p[1]) el.classList.add(p[1]);
      el.style.setProperty("--d", Math.min(i, 5) * 90 + "ms");
      targets.push(el);
    });
  });
  // once an element has appeared, hand its transform and transition back to its normal styles
  function settle(el) {
    setTimeout(function () {
      el.classList.remove("reveal", "from-left", "from-right", "zoom");
      el.style.removeProperty("--d");
    }, 1100 + (parseInt(el.style.getPropertyValue("--d"), 10) || 0));
  }

  function startChat(msgs) {
    if (msgs.dataset.played) return;
    msgs.dataset.played = "1";
    var items = $$(".bubble", msgs).filter(function (b) { return b.offsetParent !== null; });
    if (reduce) { items.forEach(function (b) { b.classList.add("show"); }); return; }
    var t = 250;
    items.forEach(function (b) {
      var incoming = b.classList.contains("in");
      if (incoming) {
        (function (bubble, at) {
          setTimeout(function () {
            var dots = document.createElement("div");
            dots.className = "typing-live";
            dots.innerHTML = "<i></i><i></i><i></i>";
            msgs.insertBefore(dots, bubble);
            setTimeout(function () { dots.remove(); bubble.classList.add("show"); }, 650);
          }, at);
        })(b, t);
        t += 650 + 450;
      } else {
        (function (bubble, at) { setTimeout(function () { bubble.classList.add("show"); }, at); })(b, t);
        t += 600;
      }
    });
    var typing = $(".typing", msgs);
    if (typing) setTimeout(function () { typing.classList.add("show"); }, t);
  }

  var watch = $$(".phone-lock, .float-feedback, .difference, .diff-col");
  if ("IntersectionObserver" in window && !reduce) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (en) {
        if (!en.isIntersecting) return;
        en.target.classList.add("in");
        io.unobserve(en.target);
        if (en.target.classList.contains("reveal")) settle(en.target);
        $$(".msgs", en.target).forEach(startChat);
        if (en.target.matches(".phone")) { var m = $(".msgs", en.target); if (m) startChat(m); }
      });
    }, { threshold: 0.18, rootMargin: "0px 0px -6% 0px" });
    targets.concat(watch).forEach(function (el) { io.observe(el); });
    $$(".phone").forEach(function (p) { io.observe(p); });
  } else {
    targets.concat(watch).forEach(function (el) { el.classList.add("in"); });
    $$(".msgs").forEach(startChat);
  }

  /* ---------- How it works: steps drive the "saved" card ---------- */
  var steps = $$(".step"), saved = $(".float-saved");
  var copy = [
    ["Message read", "Lucie reads it the way you wrote it, Pidgin and all."],
    ["Profile saved", "Lucie will remember this for every match and proposal."],
    ["Matches ready", "Reply with a number and Lucie writes your proposal."]
  ];
  var stepIdx = 1, stepTimer, stepsTouched = false;
  function setStep(i, user) {
    if (user) stepsTouched = true;
    stepIdx = i;
    steps.forEach(function (s, n) {
      var on = n === i;
      s.classList.toggle("active", on);
      s.setAttribute("aria-pressed", on ? "true" : "false");
      var ic = $(".step-icon", s); if (ic) ic.classList.toggle("strong", on);
    });
    if (saved) {
      saved.classList.add("swap");
      setTimeout(function () {
        var t = $("[data-saved-title]", saved), p = $("[data-saved-text]", saved);
        if (t) t.textContent = copy[i][0];
        if (p) p.textContent = copy[i][1];
        saved.classList.remove("swap");
        saved.classList.remove("bump"); void saved.offsetWidth; saved.classList.add("bump");
      }, 180);
    }
  }
  steps.forEach(function (s, i) {
    s.addEventListener("click", function () { setStep(i, true); });
    s.addEventListener("mouseenter", function () { if (window.matchMedia("(hover:hover)").matches && stepIdx !== i) setStep(i, true); });
    s.addEventListener("keydown", function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); setStep(i, true); } });
  });

  /* ---------- Journey: before / during / after ---------- */
  var phases = $$(".phase"), nodes = $$(".node"), rails = $$(".rail"), phaseIdx = 1, phaseTouched = false;
  function setPhase(i, user) {
    if (user) phaseTouched = true;
    phaseIdx = i;
    phases.forEach(function (p, n) { p.classList.toggle("on", n === i); });
    nodes.forEach(function (nd, n) { nd.classList.toggle("on", n === i); nd.setAttribute("aria-pressed", n === i ? "true" : "false"); });
    rails.forEach(function (r, n) { r.style.setProperty("--fill", n <= i ? 1 : 0); });
  }
  phases.forEach(function (p, i) {
    p.addEventListener("click", function () { setPhase(i, true); });
    p.addEventListener("mouseenter", function () { if (window.matchMedia("(hover:hover)").matches && phaseIdx !== i) setPhase(i, true); });
    p.addEventListener("focus", function () { setPhase(i, true); });
  });
  nodes.forEach(function (nd, i) { nd.addEventListener("click", function () { setPhase(i, true); }); });
  setPhase(1);

  /* ---------- Gentle auto-cycle while in view, until the visitor touches them ---------- */
  function cycle(sectionSel, get, advance, stopped) {
    var sec = $(sectionSel), inView = false, hover = false;
    if (!sec || reduce || !("IntersectionObserver" in window)) return;
    new IntersectionObserver(function (en) { inView = en[0].isIntersecting; }, { threshold: 0.4 }).observe(sec);
    sec.addEventListener("mouseenter", function () { hover = true; });
    sec.addEventListener("mouseleave", function () { hover = false; });
    setInterval(function () { if (inView && !hover && !stopped()) advance((get() + 1) % 3); }, 4200);
  }
  cycle("#how", function () { return stepIdx; }, function (i) { setStep(i, false); }, function () { return stepsTouched; });
  cycle(".journey", function () { return phaseIdx; }, function (i) { setPhase(i, false); }, function () { return phaseTouched; });

  /* ---------- FAQ accordion (one open at a time, animated) ---------- */
  var faq = $$(".faq-item");
  function animate(d, open) {
    var p = $("p", d);
    if (d._anim) d._anim.cancel();
    if (reduce) { d.open = open; return; }
    if (open) {
      d.open = true;
      var h = p.offsetHeight;
      d._anim = p.animate([{ height: "0px", opacity: 0 }, { height: h + "px", opacity: 1 }], { duration: 320, easing: "cubic-bezier(.2,.7,.2,1)" });
      d._anim.onfinish = function () { d._anim = null; };
    } else {
      var h2 = p.offsetHeight;
      d._anim = p.animate([{ height: h2 + "px", opacity: 1 }, { height: "0px", opacity: 0 }], { duration: 240, easing: "ease-in" });
      d._anim.onfinish = function () { d.open = false; d._anim = null; };
    }
  }
  faq.forEach(function (d) {
    $("summary", d).addEventListener("click", function (e) {
      e.preventDefault();
      var willOpen = !d.open || (d._anim && !d.open);
      faq.forEach(function (o) { if (o !== d && o.open) animate(o, false); });
      animate(d, willOpen);
    });
  });

  /* ---------- Soft parallax on the hero side cards and floating cards ---------- */
  if (!reduce && window.matchMedia("(hover:hover)").matches) {
    var hero = $(".hero"), layers = $$(".side-card");
    if (hero) hero.addEventListener("mousemove", function (e) {
      var r = hero.getBoundingClientRect(), x = (e.clientX - r.left) / r.width - 0.5, y = (e.clientY - r.top) / r.height - 0.5;
      layers.forEach(function (l, i) { l.style.translate = (x * (i ? 16 : -16)) + "px " + (y * 10) + "px"; });
    });
    if (hero) hero.addEventListener("mouseleave", function () { layers.forEach(function (l) { l.style.translate = ""; }); });
  }
})();
