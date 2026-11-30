/* Admin panel: row actions (deactivate, close, delete) call the JSON API, then reload.
   Buttons use data-ap-action = patch | delete, data-url, data-body (JSON), and optionally
   data-confirm-title / data-confirm / data-confirm-label / data-danger to ask first.
   Also the mobile menu toggle. Sign out is handled by navbar.js. */
(function () {
  "use strict";

  var dialog = document.getElementById("ap-confirm");
  var toast = document.querySelector("[data-toast]");
  var toastTimer;

  function showToast(message) {
    if (!toast) return;
    toast.textContent = message;
    toast.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(function () { toast.hidden = true; }, 7000);
  }

  // Resolves true when the admin picks the confirm button.
  function confirmFirst(button) {
    return new Promise(function (resolve) {
      if (!dialog || typeof dialog.showModal !== "function") {
        resolve(window.confirm(button.dataset.confirm));
        return;
      }
      var ok = dialog.querySelector("[data-confirm-ok]");
      dialog.querySelector("[data-confirm-title]").textContent = button.dataset.confirmTitle || "Are you sure?";
      dialog.querySelector("[data-confirm-text]").textContent = button.dataset.confirm;
      ok.textContent = button.dataset.confirmLabel || "Confirm";
      ok.classList.toggle("btn--solid-danger", button.hasAttribute("data-danger"));
      ok.classList.toggle("btn--primary", !button.hasAttribute("data-danger"));
      dialog.returnValue = "";
      dialog.addEventListener("close", function onClose() {
        dialog.removeEventListener("close", onClose);
        resolve(dialog.returnValue === "confirm");
      });
      dialog.showModal();
    });
  }

  function run(button) {
    var label = button.textContent;
    var url = button.dataset.url;
    button.disabled = true;
    button.textContent = button.dataset.busy || "Please wait…";

    var request = button.dataset.apAction === "delete"
      ? window.RaketAPI.del(url)
      : window.RaketAPI.patch(url, JSON.parse(button.dataset.body || "{}"));

    request.then(function (res) {
      if (res.ok) { window.location.reload(); return; }
      button.disabled = false;
      button.textContent = label;
      if (res.status === 401) {
        window.location.href = "/signin/?next=" + encodeURIComponent(window.location.pathname + window.location.search);
        return;
      }
      showToast(res.error.message);
    });
  }

  document.addEventListener("click", function (e) {
    var button = e.target.closest("[data-ap-action]");
    if (!button || !window.RaketAPI) return;
    if (!button.dataset.confirm) { run(button); return; }
    confirmFirst(button).then(function (yes) { if (yes) run(button); });
  });

  // Mobile menu
  var rail = document.querySelector("[data-rail]");
  var toggle = document.querySelector("[data-rail-toggle]");
  function setRail(open) {
    rail.classList.toggle("is-open", open);
    toggle.setAttribute("aria-expanded", String(open));
  }
  if (rail && toggle) {
    toggle.addEventListener("click", function () {
      setRail(toggle.getAttribute("aria-expanded") !== "true");
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && toggle.getAttribute("aria-expanded") === "true") {
        setRail(false);
        toggle.focus();
      }
    });
  }
})();
