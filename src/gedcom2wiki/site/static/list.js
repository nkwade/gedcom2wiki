// The filter box on the list pages and the report.
"use strict";

(() => {
  const { normalize } = window.gedcom2wiki;
  const input = document.querySelector("[data-filter]");
  if (!input) return;
  const items = [...document.querySelectorAll(input.dataset.filter)].map((node) => ({
    node,
    text: normalize(node.textContent),
  }));
  const sections = [...document.querySelectorAll("#list section")];
  const groups = [...document.querySelectorAll("#list details")];
  const toggleAll = document.getElementById("toggle-all");

  // Which groups the reader left open. It is kept with this visit to the page, so that
  // going back from a person shows the list as it was.
  const kept = history.state?.closed;
  if (kept) groups.forEach((group, i) => (group.open = !kept.includes(i)));
  const opened = new Map(groups.map((group) => [group, group.open]));

  const filterWords = () => normalize(input.value).split(/\s+/).filter(Boolean);

  function remember() {
    if (!filterWords().length) for (const group of groups) opened.set(group, group.open);
    const closed = groups.flatMap((group, i) => (opened.get(group) ? [] : [i]));
    history.replaceState({ closed }, "");
    if (toggleAll) {
      toggleAll.textContent = groups.some((group) => group.open) ? "Collapse all" : "Expand all";
    }
  }
  for (const group of groups) group.addEventListener("toggle", remember);

  if (toggleAll && groups.length) {
    toggleAll.hidden = false;
    toggleAll.addEventListener("click", () => {
      const open = !groups.some((group) => group.open);
      for (const group of groups) group.open = open;
    });
  }

  function filter() {
    const words = filterWords();
    let matches = 0;
    for (const { node, text } of items) {
      node.hidden = !words.every((word) => text.includes(word));
      matches += !node.hidden;
    }
    for (const section of sections) section.hidden = !section.querySelector("li:not([hidden])");
    // Matches must be seen, so open every group while there is a filter
    for (const group of groups) group.open = words.length > 0 || opened.get(group);
    document.getElementById("no-matches").hidden = matches > 0;
  }
  input.addEventListener("input", filter);
  if (input.value) filter(); // kept by the browser when going back

  // Links from people's pages lead to an issue that may be in a closed group
  function reveal() {
    const target = document.getElementById(decodeURIComponent(location.hash.slice(1)));
    const group = target?.closest("details") ?? target?.querySelector("details");
    if (!group) return;
    group.open = true;
    target.scrollIntoView({ block: target.matches("li") ? "center" : "start" });
  }
  window.addEventListener("hashchange", () => {
    reveal();
    remember();
  });
  // Clicking the same letter again does not change the address
  document.querySelector(".letters")?.addEventListener("click", (event) => {
    if (event.target.hash && event.target.hash === location.hash) reveal();
  });
  if (!kept) reveal();
})();
