// Kanban: SortableJS moves the cards, HTMX posts the target column (hx-trigger="moved").
(function () {
  "use strict";

  function refreshColumn(column) {
    var cards = column.querySelectorAll(".kanban-card").length;
    var count = column.closest("section").querySelector("[data-count]");
    if (count) count.textContent = cards;
    var empty = column.querySelector(".kanban-empty");
    if (empty) empty.classList.toggle("hidden", cards > 0);
  }

  function reloadBoard() {
    htmx.ajax("GET", window.location.href, { target: "#board", swap: "outerHTML" });
  }

  function init(root) {
    root.querySelectorAll(".kanban-column").forEach(function (column) {
      if (column.sortable) return;
      column.sortable = new Sortable(column, {
        group: "board",
        draggable: ".kanban-card",
        animation: 180,
        easing: "cubic-bezier(0.2, 0.8, 0.2, 1)",
        ghostClass: "kanban-ghost",
        chosenClass: "kanban-chosen",
        // Phones: a short press starts the drag, a swipe scrolls the board.
        delay: 180,
        delayOnTouchOnly: true,
        filter: "details, summary, button",
        preventOnFilter: false,
        onEnd: function (event) {
          refreshColumn(event.from);
          refreshColumn(event.to);
          if (event.from !== event.to || event.oldIndex !== event.newIndex) {
            htmx.trigger(event.to, "moved");
          }
        },
      });
    });
  }

  // Menu fallback ("Move to …"): move the card in the DOM after the server agrees.
  document.body.addEventListener("htmx:afterRequest", function (event) {
    var button = event.detail.elt;
    if (!button.dataset || !button.dataset.moveTo) return;
    if (!event.detail.successful) return;
    var card = button.closest(".kanban-card");
    var target = document.querySelector('.kanban-column[data-status="' + button.dataset.moveTo + '"]');
    var source = card.parentElement;
    target.insertBefore(card, target.querySelector(".kanban-card"));
    card.querySelector("details").removeAttribute("open");
    card.classList.add("animate-pop");
    refreshColumn(source);
    refreshColumn(target);
    // The card's menu lists the other statuses: reload to rebuild it.
    reloadBoard();
  });

  // A refused move (403): put everything back as the server sees it.
  document.body.addEventListener("htmx:responseError", function (event) {
    if (event.detail.elt.closest && event.detail.elt.closest("#board")) reloadBoard();
  });

  document.addEventListener("DOMContentLoaded", function () { init(document); });
  document.body.addEventListener("htmx:load", function (event) { init(event.detail.elt); });
})();
