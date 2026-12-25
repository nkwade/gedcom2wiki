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
  const opened = new Map(groups.map((group) => [group, group.open]));

  function filter() {
    const words = normalize(input.value).split(/\s+/).filter(Boolean);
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
  window.addEventListener("hashchange", reveal);
  reveal();
})();
