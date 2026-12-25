// The search box on every page, and helpers shared with tree.js.
"use strict";

window.gedcom2wiki = (() => {
  const root = document.body.dataset.root;
  const MAX_RESULTS = 12;

  // Same rule as file_name() in filters.py
  function pageUrl(folder, id) {
    const safe = id.replace(/[^A-Za-z0-9_@.-]/gu, (c) => `-${c.codePointAt(0).toString(16)}-`);
    return `${root}${folder}/${safe}.html`;
  }

  // Pages opened from disk cannot use fetch(), so the data is a script that is
  // only added once someone searches.
  let loading;
  function loadData() {
    loading ??= new Promise((resolve, reject) => {
      if (window.FAMILY_TREE) return resolve(window.FAMILY_TREE);
      const script = document.createElement("script");
      script.src = `${root}static/data.js`;
      script.onload = () => resolve(window.FAMILY_TREE);
      script.onerror = reject;
      document.head.append(script);
    });
    return loading;
  }

  const normalize = (text) =>
    text.normalize("NFKD").replace(/\p{M}/gu, "").replace(/_/g, " ").toLowerCase();

  let index;
  async function search(query) {
    const tree = await loadData();
    index ??= [
      ...Object.entries(tree.persons).map(([id, [name, years]]) => ({ folder: "persons", id, name, detail: years })),
      ...Object.entries(tree.families).map(([id, [name]]) => ({ folder: "families", id, name: `Family of ${name}`, detail: "" })),
    ].map((entry) => ({ ...entry, text: ` ${normalize(`${entry.name} ${entry.detail}`)}` }));

    const words = normalize(query).split(/\s+/).filter(Boolean);
    if (!words.length) return [];
    const matches = index.filter((entry) => words.every((word) => entry.text.includes(word)));
    // Matches at the start of words first, then people before families
    const score = (entry) =>
      2 * words.filter((word) => entry.text.includes(` ${word}`)).length + (entry.folder === "persons");
    return matches.sort((a, b) => score(b) - score(a)).slice(0, MAX_RESULTS);
  }

  const input = document.querySelector(".search input");
  const list = document.getElementById("search-results");
  const onTreePage = document.getElementById("tree") !== null;
  let selected = -1;

  function close() {
    list.hidden = true;
    input.setAttribute("aria-expanded", "false");
    input.removeAttribute("aria-activedescendant");
    selected = -1;
  }

  function select(position) {
    const items = [...list.querySelectorAll('[role="option"]')];
    if (!items.length) return;
    selected = (position + items.length) % items.length;
    items.forEach((item, i) => item.setAttribute("aria-selected", String(i === selected)));
    items[selected].scrollIntoView({ block: "nearest" });
    input.setAttribute("aria-activedescendant", items[selected].id);
  }

  function show(results) {
    list.replaceChildren(
      ...results.map((entry, i) => {
        const item = document.createElement("li");
        item.id = `search-result-${i}`;
        item.role = "option";
        const link = document.createElement("a");
        link.tabIndex = -1;
        link.href = onTreePage && entry.folder === "persons"
          ? `#${encodeURIComponent(entry.id)}`
          : pageUrl(entry.folder, entry.id);
        const detail = document.createElement("span");
        detail.className = "years";
        detail.textContent = entry.detail;
        link.append(entry.name, " ", detail);
        item.append(link);
        return item;
      }),
    );
    if (!results.length) {
      const item = document.createElement("li");
      item.className = "empty";
      item.textContent = "No matches";
      list.append(item);
    }
    list.hidden = false;
    input.setAttribute("aria-expanded", "true");
    selected = -1;
    input.removeAttribute("aria-activedescendant");
  }

  input.addEventListener("focus", () => loadData().catch(() => {}), { once: true });
  input.addEventListener("input", async () => {
    const query = input.value;
    if (!query.trim()) return close();
    const results = await search(query);
    if (query === input.value) show(results); // ignore answers to older queries
  });
  input.addEventListener("keydown", (event) => {
    if (list.hidden) return;
    if (event.key === "ArrowDown") select(selected + 1);
    else if (event.key === "ArrowUp") select(selected < 0 ? -1 : selected - 1);
    else if (event.key === "Enter") list.querySelectorAll("a")[Math.max(selected, 0)]?.click();
    else if (event.key === "Escape") close();
    else return;
    event.preventDefault();
  });
  list.addEventListener("click", (event) => {
    if (!event.target.closest("a")) return;
    input.value = "";
    close();
  });
  document.addEventListener("click", (event) => {
    if (!event.target.closest(".search")) close();
  });

  return { pageUrl };
})();
