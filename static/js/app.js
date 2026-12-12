// Small progressive enhancements; every page works without JavaScript.
(function () {
  "use strict";

  // --- Theme toggle -------------------------------------------------------
  document.addEventListener("click", function (event) {
    var toggle = event.target.closest("[data-theme-toggle]");
    if (!toggle) return;
    var dark = !document.documentElement.classList.contains("dark");
    document.documentElement.classList.toggle("dark", dark);
    localStorage.setItem("theme", dark ? "dark" : "light");
    document.dispatchEvent(new CustomEvent("themechange", { detail: { dark: dark } }));
  });

  // --- Mobile navigation drawer --------------------------------------------
  document.addEventListener("click", function (event) {
    var open = event.target.closest("[data-drawer-open]");
    var close = event.target.closest("[data-drawer-close]");
    var drawer = document.getElementById("mobile-drawer");
    if (!drawer) return;
    if (open) {
      drawer.hidden = false;
      document.body.classList.add("overflow-hidden");
    } else if (close) {
      drawer.hidden = true;
      document.body.classList.remove("overflow-hidden");
    }
  });
  document.addEventListener("keydown", function (event) {
    var drawer = document.getElementById("mobile-drawer");
    if (event.key === "Escape" && drawer && !drawer.hidden) {
      drawer.hidden = true;
      document.body.classList.remove("overflow-hidden");
    }
  });

  // --- Dropdowns (<details data-dropdown>): close on outside click ----------
  document.addEventListener("click", function (event) {
    document.querySelectorAll("details[data-dropdown][open]").forEach(function (menu) {
      if (!menu.contains(event.target)) menu.removeAttribute("open");
    });
  });

  // --- Toasts ---------------------------------------------------------------
  function toast(message, level) {
    var region = document.getElementById("toasts");
    if (!region) return;
    var item = document.createElement("div");
    item.className =
      "pointer-events-auto flex items-start gap-3 rounded-xl border px-4 py-3 text-sm shadow-lg " +
      "animate-slide-up bg-white border-zinc-200 text-zinc-800 dark:bg-zinc-900 " +
      "dark:border-zinc-700 dark:text-zinc-100";
    var dot = document.createElement("span");
    dot.className =
      "mt-1.5 size-2 shrink-0 rounded-full " +
      (level === "error" ? "bg-red-500" : level === "warning" ? "bg-amber-500" : "bg-emerald-500");
    var text = document.createElement("p");
    text.textContent = message;
    item.append(dot, text);
    region.append(item);
    setTimeout(function () {
      item.style.transition = "opacity .3s, transform .3s";
      item.style.opacity = "0";
      item.style.transform = "translateY(8px)";
      setTimeout(function () { item.remove(); }, 300);
    }, 4000);
  }
  window.taskManagerToast = toast;
  // Server-sent toasts: HX-Trigger: {"toast": {"message": "...", "level": "success"}}
  document.body.addEventListener("toast", function (event) {
    toast(event.detail.message, event.detail.level);
  });
  // Django messages rendered into the page.
  document.querySelectorAll("[data-toast]").forEach(function (node) {
    toast(node.dataset.toast, node.dataset.level);
    node.remove();
  });

  // --- HTMX: CSRF header and friendly errors --------------------------------
  document.body.addEventListener("htmx:configRequest", function (event) {
    var token = document.querySelector("meta[name=csrf-token]");
    if (token) event.detail.headers["X-CSRFToken"] = token.content;
  });
  document.body.addEventListener("htmx:responseError", function (event) {
    var status = event.detail.xhr.status;
    toast(
      status === 403
        ? "You do not have permission to do that."
        : status === 413
          ? "The file is too large."
          : "Something went wrong (" + status + "). Please try again.",
      "error"
    );
  });
  document.body.addEventListener("htmx:sendError", function () {
    toast("No connection to the server.", "error");
  });
})();

// Demo button: show progress while the first visit loads the demo company.
document.addEventListener("submit", function (event) {
  var form = event.target.closest("[data-demo-form]");
  if (!form) return;
  var button = form.querySelector("button");
  button.disabled = true;
  button.setAttribute("aria-busy", "true");
  button.querySelector("span").textContent = button.dataset.loadingText;
});

// Top progress bar for HTMX requests (shown only if a request takes > 150 ms).
(function () {
  var active = 0;
  var timer = null;
  var root = document.documentElement;
  function start() {
    active += 1;
    if (active === 1) timer = setTimeout(function () { root.classList.add("is-loading"); }, 150);
  }
  function stop() {
    active = Math.max(0, active - 1);
    if (active === 0) {
      clearTimeout(timer);
      root.classList.remove("is-loading");
    }
  }
  function background(event) {
    return event.detail.elt && event.detail.elt.closest("#bell");
  }
  document.addEventListener("htmx:beforeRequest", function (e) { if (!background(e)) start(); });
  document.addEventListener("htmx:afterRequest", function (e) { if (!background(e)) stop(); });
})();
