(function () {
  "use strict";

  // Mobile menu
  var btn = document.querySelector(".menu-btn");
  var menu = document.getElementById("mobile-menu");
  if (btn && menu) {
    var set = function (open) {
      menu.hidden = !open;
      btn.setAttribute("aria-expanded", open ? "true" : "false");
    };
    set(false);
    btn.addEventListener("click", function () { set(menu.hidden); });
    menu.addEventListener("click", function (e) {
      if (e.target.closest("a")) set(false);
    });
  }

  // WhatsApp is not live yet: say so instead of opening a dead link.
  var toast = document.querySelector(".toast");
  var timer;
  document.querySelectorAll("[data-whatsapp]").forEach(function (a) {
    a.addEventListener("click", function (e) {
      e.preventDefault();
      if (!toast) return;
      toast.hidden = false;
      clearTimeout(timer);
      timer = setTimeout(function () { toast.hidden = true; }, 3500);
    });
  });
})();
