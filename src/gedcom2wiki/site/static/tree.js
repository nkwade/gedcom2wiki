// The tree view: one person, with their ancestors above and descendants below.
"use strict";

(() => {
  const { persons, families, start } = window.FAMILY_TREE;
  const { pageUrl } = window.gedcom2wiki;

  const CARD = { width: 184, height: 66 };
  const SPACING = { x: 200, y: 124 };
  const FIRST_GENERATIONS = 3; // generations opened at first, if they fit...
  const FIRST_CARDS = 24; // ...within this many cards in each direction

  const NAME = 0, FAMC = 2, FAMS = 3; // fields of a person
  const PARENTS = 1, CHILDREN = 2; // fields of a family

  const relatives = {
    up: (id) => persons[id][FAMC].flatMap((f) => families[f][PARENTS]),
    down: (id) => persons[id][FAMS].flatMap((f) => families[f][CHILDREN]),
  };
  const spouses = (id) =>
    persons[id][FAMS].flatMap((f) => families[f][PARENTS]).filter((other) => other !== id);

  const viewport = document.getElementById("tree");
  const canvas = viewport.querySelector(".tree-canvas");
  const links = d3.select(viewport.querySelector(".tree-links"));
  const cards = viewport.querySelector(".tree-cards");

  let focus;
  let choices; // branches opened or closed by hand: "up/@I1@" -> boolean

  // Going one generation at a time means that someone reachable by several paths is
  // drawn at the closest one. Elsewhere they are a "repeat" that is never expanded,
  // which also stops loops in the data.
  function grow(direction) {
    const root = { id: focus, direction, children: [] };
    const drawn = new Set([focus]);
    let generation = [root];
    let count = 0;
    for (let depth = 0; generation.length; depth++) {
      const next = generation.map((node) =>
        node.repeat ? [] : [...new Set(relatives[direction](node.id))]);
      const size = next.reduce((sum, ids) => sum + ids.length, 0);
      const openAll = depth === 0 || (depth < FIRST_GENERATIONS && count + size <= FIRST_CARDS);
      generation = generation.flatMap((node, i) => {
        node.hidden = next[i].length;
        if (!next[i].length || !(choices.get(`${direction}/${node.id}`) ?? openAll)) return [];
        node.open = true;
        node.children = next[i].map((id) => {
          const repeat = drawn.has(id);
          drawn.add(id);
          return { id, direction, repeat, children: [] };
        });
        return node.children;
      });
      count += generation.length;
    }
    return root;
  }

  function layout(direction) {
    const tree = d3.tree().nodeSize([SPACING.x, SPACING.y]).separation(() => 1);
    const root = tree(d3.hierarchy(grow(direction)));
    if (direction === "up") root.each((node) => { node.y = -node.y; });
    return root;
  }

  function element(tag, className, text) {
    const node = document.createElement(tag);
    node.className = className;
    if (text) node.textContent = text;
    return node;
  }

  function card({ data, x, y, depth }) {
    const [name, years] = persons[data.id];
    const box = element("div", "tree-card");
    box.classList.toggle("focus", depth === 0);
    box.classList.toggle("repeat", Boolean(data.repeat));
    box.style.left = `${x - CARD.width / 2}px`;
    box.style.top = `${y - CARD.height / 2}px`;

    const link = element("a", "name", name);
    link.href = `#${encodeURIComponent(data.id)}`;
    link.title = data.repeat ? `${name} (also shown elsewhere in this tree)` : name;
    const married = spouses(data.id).map((id) => persons[id][NAME]);
    const spouse = element("span", "spouse", married.length ? `m. ${married.join(", ")}` : "");
    spouse.title = married.join(", ");
    const open = element("a", "open", "↗");
    open.href = pageUrl("persons", data.id);
    open.title = `Open the page of ${name}`;
    open.setAttribute("aria-label", open.title);
    for (const anchor of [link, open]) anchor.draggable = false; // or it blocks panning
    box.append(link, element("span", "years", years), spouse, open);
    return box;
  }

  function toggle({ data, x, y }) {
    const button = element("button", "tree-toggle", data.open ? "−" : `+${data.hidden}`);
    const side = data.direction === "up" ? -1 : 1;
    button.type = "button";
    button.dataset.key = `${data.direction}/${data.id}`;
    button.style.left = `${x}px`;
    button.style.top = `${y + side * (CARD.height / 2 + 12)}px`;
    const what = data.direction === "up" ? "parents" : "children";
    button.setAttribute("aria-label", `${what} of ${persons[data.id][NAME]}`);
    button.setAttribute("aria-expanded", String(Boolean(data.open)));
    button.addEventListener("click", () => {
      choices.set(button.dataset.key, !data.open);
      const moved = render().get(button.dataset.key);
      // Keep the clicked card where it was, although the layout around it has changed
      d3.select(viewport).call(zoom.translateBy, x - moved.x, y - moved.y);
      cards.querySelector(`[data-key="${CSS.escape(button.dataset.key)}"]`)?.focus({ preventScroll: true });
    });
    return button;
  }

  function render() {
    const up = layout("up");
    const down = layout("down");
    const line = d3.linkVertical().x((d) => d.x).y((d) => d.y);
    links.selectAll("path").data([...up.links(), ...down.links()]).join("path").attr("d", line);

    const nodes = [...down.descendants(), ...up.descendants()];
    cards.replaceChildren(
      ...nodes.filter((node) => node.depth > 0 || node.data.direction === "down").map(card),
      ...nodes.filter((node) => node.data.hidden).map(toggle),
    );
    return new Map(nodes.filter((n) => !n.data.repeat).map((n) => [`${n.data.direction}/${n.data.id}`, n]));
  }

  const zoom = d3.zoom()
    .scaleExtent([0.15, 2])
    .on("zoom", ({ transform }) => {
      canvas.style.transform = `translate(${transform.x}px, ${transform.y}px) scale(${transform.k})`;
    });

  function center() {
    let id = "";
    try {
      id = decodeURIComponent(location.hash.slice(1));
    } catch { /* a malformed link: use the first person */ }
    focus = Object.hasOwn(persons, id) ? id : start;
    if (!focus) return;
    choices = new Map();
    const title = document.getElementById("tree-title");
    title.textContent = persons[focus][NAME];
    document.title = `${persons[focus][NAME]} · Tree`;

    const nodes = [...render().values()];
    // Fit the whole tree if that leaves it readable, always centered on the person
    const reach = (axis) => Math.max(...nodes.map((n) => Math.abs(n[axis])));
    const { clientWidth: width, clientHeight: height } = viewport;
    const fit = Math.min(width / (2 * reach("x") + SPACING.x), height / (2 * reach("y") + SPACING.y));
    const scale = Math.min(1, Math.max(0.6, fit));
    d3.select(viewport).call(zoom.transform, d3.zoomIdentity.translate(width / 2, height / 2).scale(scale));
  }

  d3.select(viewport).call(zoom).on("dblclick.zoom", null);
  window.addEventListener("hashchange", center);
  center();
})();
