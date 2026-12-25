// The search boxes on every page, and helpers shared with the other scripts.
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
    text.normalize("NFKD").replace(/\p{M}/gu, "").toLowerCase();

  // Create an element: element("a", { className: "name", href: "#" }, "text", child)
  function element(tag, properties = {}, ...children) {
    const node = Object.assign(document.createElement(tag), properties);
    node.append(...children);
    return node;
  }

  // Kinds are listed with the most wanted first; "extra" is searched but not shown
  let index;
  function buildIndex(tree) {
    const people = Object.entries(tree.persons).map(([id, [name, years, , , , title]]) =>
      ({ kind: "persons", id, name, detail: years, extra: title }));
    const surnames = tree.surnames.map(([name, page, count]) =>
      ({ kind: "surnames", id: page, name, detail: `surname · ${count}` }));
    const families = Object.entries(tree.families).map(([id, [name]]) =>
      ({ kind: "families", id, name: `Family of ${name}`, detail: "" }));
    const places = tree.places.map(([name, page]) =>
      ({ kind: "places", id: page, name, detail: "place" }));
    return [...surnames, ...people, ...places, ...families].map((entry, order) => ({
      ...entry,
      order,
      text: ` ${normalize(entry.name)}`,
      more: ` ${normalize(`${entry.detail} ${entry.extra ?? ""}`)}`,
    }));
  }

  async function search(query, kinds) {
    index ??= buildIndex(await loadData());
    const words = normalize(query).split(/[\s,]+/).filter(Boolean);
    if (!words.length) return [];
    // Names count most, and the start of a word more than its middle
    const score = (entry) => {
      let total = 0;
      for (const word of words) {
        if (entry.text.includes(` ${word}`)) total += 4;
        else if (entry.text.includes(word)) total += 2;
        else if (entry.more.includes(` ${word}`)) total += 1;
        else return 0;
      }
      return total + (entry.text.trim() === words.join(" "));
    };
    return index
      .filter((entry) => !kinds || kinds.includes(entry.kind))
      .map((entry) => [score(entry), entry])
      .filter(([points]) => points)
      .sort(([a, first], [b, second]) => b - a || first.order - second.order)
      .slice(0, MAX_RESULTS)
      .map(([, entry]) => entry);
  }

  // Make a search box work. By default a result is a link to its page; urlOf and
  // onChoose can change where it leads and what else happens.
  function searchBox(box, { kinds, urlOf, onChoose } = {}) {
    const input = box.querySelector("input");
    const list = box.querySelector(".results");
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
      list.replaceChildren(...results.map((entry, i) => {
        const url = urlOf?.(entry) ?? pageUrl(entry.kind, entry.id);
        const link = element("a", { href: url, tabIndex: -1 },
          element("span", {}, entry.name),
          element("span", { className: "years", textContent: entry.detail }));
        link.addEventListener("click", (event) => {
          input.value = "";
          close();
          if (onChoose) {
            event.preventDefault();
            onChoose(entry);
          }
        });
        return element("li", { id: `${list.id}-${i}`, role: "option" }, link);
      }));
      if (!results.length) list.append(element("li", { className: "empty" }, "No matches"));
      list.hidden = false;
      input.setAttribute("aria-expanded", "true");
      input.removeAttribute("aria-activedescendant");
      selected = -1;
    }

    input.addEventListener("focus", () => loadData().catch(() => {}), { once: true });
    input.addEventListener("input", async () => {
      const query = input.value;
      if (!query.trim()) return close();
      const results = await search(query, kinds);
      if (query === input.value) show(results); // ignore answers to older queries
    });
    input.addEventListener("keydown", (event) => {
      if (event.key === "Enter") event.preventDefault(); // never submit a form
      if (list.hidden) return;
      if (event.key === "ArrowDown") select(selected + 1);
      else if (event.key === "ArrowUp") select(selected < 0 ? -1 : selected - 1);
      else if (event.key === "Enter") list.querySelectorAll("a")[Math.max(selected, 0)]?.click();
      else if (event.key === "Escape") close();
      else return;
      event.preventDefault();
    });
    document.addEventListener("click", (event) => {
      if (!box.contains(event.target)) close();
    });
  }

  const main = document.querySelector("[data-search]");
  const onTreePage = document.getElementById("tree") !== null;
  if (main) {
    searchBox(main, {
      urlOf: (entry) =>
        onTreePage && entry.kind === "persons" ? `#${encodeURIComponent(entry.id)}` : null,
    });
  }

  return { pageUrl, element, normalize, searchBox };
})();
