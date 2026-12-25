// The tree view: one person, with their ancestors above and descendants below.
"use strict";

(() => {
  const { persons, families, start } = window.FAMILY_TREE;
  const { pageUrl, element } = window.gedcom2wiki;

  const CARD = { width: 190, height: 62 };
  const SPOUSE = { width: 200, height: 40 };
  const SPACING = 206; // between the centers of cards next to each other
  const GENERATION = { up: 116, down: 180 };
  const TO_SPOUSE = 76; // from a person down to who they had children with
  const FIRST_GENERATIONS = 2; // generations opened at first, if they fit...
  const FIRST_CARDS = 24; // ...within this many cards in each direction

  const NAME = 0, YEARS = 1, FAMC = 2, FAMS = 3; // fields of a person
  const PARENTS = 1, CHILDREN = 2, MARRIED = 3; // fields of a family

  const viewport = document.getElementById("tree");
  const canvas = viewport.querySelector(".tree-canvas");
  const links = d3.select(viewport.querySelector(".tree-links"));
  const cards = viewport.querySelector(".tree-cards");

  let focus;
  let choices; // branches opened or closed by hand: "up/@I1@" -> boolean

  // Who comes next: the parents, or the children of each marriage below the spouse
  function groups(direction, id) {
    if (direction === "up") {
      const parents = [...new Set(persons[id][FAMC].flatMap((f) => families[f][PARENTS]))];
      return parents.length ? [{ people: parents }] : [];
    }
    return persons[id][FAMS].map((f) => ({
      family: f,
      spouse: families[f][PARENTS].find((other) => other !== id),
      married: families[f][MARRIED],
      people: families[f][CHILDREN],
    })).filter((group) => group.spouse || group.people.length);
  }

  // Going one generation at a time means that someone reachable by several paths is
  // drawn at the closest one. Elsewhere they are a "repeat" that is never expanded,
  // which also stops loops in the data.
  function grow(direction) {
    const root = { id: focus, direction, children: [] };
    const drawn = new Set([focus]);
    let generation = [root];
    let count = 0;
    for (let depth = 0; generation.length; depth++) {
      const next = generation.map((node) => (node.repeat ? [] : groups(direction, node.id)));
      const size = d3.sum(next.flat(), (group) => group.people.length);
      const openAll = depth === 0 || (depth < FIRST_GENERATIONS && count + size <= FIRST_CARDS);
      generation = generation.flatMap((node, i) => {
        node.hidden = d3.sum(next[i], (group) => group.people.length + (group.spouse ? 1 : 0));
        if (!node.hidden || !(choices.get(`${direction}/${node.id}`) ?? openAll)) return [];
        node.open = true;
        const people = [];
        for (const group of next[i]) {
          const below = group.people.map((id) => {
            const repeat = drawn.has(id);
            drawn.add(id);
            return { id, direction, repeat, children: [] };
          });
          people.push(...below);
          if (direction === "up") node.children = below;
          else node.children.push({ union: true, ...group, direction, children: below });
        }
        return people;
      });
      count += generation.length;
    }
    return root;
  }

  function layout(direction) {
    const tree = d3.tree().nodeSize([SPACING, 1]).separation(() => 1);
    const root = tree(d3.hierarchy(grow(direction)));
    root.each((node) => {
      if (direction === "up") node.y = -node.depth * GENERATION.up;
      else node.y = Math.floor(node.depth / 2) * GENERATION.down + (node.data.union ? TO_SPOUSE : 0);
    });
    return root;
  }

  function box(id, size, x, y, className) {
    const [name, years] = persons[id];
    const link = element("a", { className: "name", title: name, href: `#${encodeURIComponent(id)}` }, name);
    const open = element("a", { className: "open", href: pageUrl("persons", id), title: `Open the page of ${name}` }, "↗");
    open.setAttribute("aria-label", open.title);
    for (const anchor of [link, open]) anchor.draggable = false; // or it blocks panning
    const node = element("div", { className }, link, element("span", { className: "years" }, years), open);
    Object.assign(node.style, {
      left: `${x - size.width / 2}px`,
      top: `${y - size.height / 2}px`,
      width: `${size.width}px`,
      height: `${size.height}px`,
    });
    return node;
  }

  function card({ data, x, y, depth }) {
    if (data.union) {
      if (!data.spouse) return "";
      const node = box(data.spouse, SPOUSE, x, y, "tree-card spouse");
      const years = node.querySelector(".years");
      years.textContent = data.married ? `married ${data.married}` : years.textContent;
      return node;
    }
    const node = box(data.id, CARD, x, y, "tree-card");
    node.classList.toggle("focus", depth === 0);
    node.classList.toggle("repeat", Boolean(data.repeat));
    if (data.repeat) node.querySelector(".name").title += " (also shown elsewhere in this tree)";
    return node;
  }

  function toggle({ data, x, y }) {
    const button = element("button", { type: "button", className: "tree-toggle" }, data.open ? "−" : `+${data.hidden}`);
    const side = data.direction === "up" ? -1 : 1;
    button.dataset.key = `${data.direction}/${data.id}`;
    button.style.left = `${x}px`;
    button.style.top = `${y + side * (CARD.height / 2 + 9)}px`;
    const what = data.direction === "up" ? "Parents" : "Family";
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

  let drawnNodes = [];
  function render() {
    const up = layout("up");
    const down = layout("down");
    const line = d3.linkVertical().x((d) => d.x).y((d) => d.y);
    links.selectAll("path").data([...up.links(), ...down.links()]).join("path").attr("d", line);

    drawnNodes = [...down.descendants(), ...up.descendants()];
    cards.replaceChildren(
      ...drawnNodes.filter((node) => node.depth > 0 || node.data.direction === "down").map(card),
      ...drawnNodes.filter((node) => node.data.hidden).map(toggle),
    );
    return new Map(drawnNodes
      .filter(({ data }) => !data.repeat && !data.union)
      .map((node) => [`${node.data.direction}/${node.data.id}`, node]));
  }

  const zoom = d3.zoom()
    .scaleExtent([0.1, 2])
    .on("zoom", ({ transform }) => {
      canvas.style.transform = `translate(${transform.x}px, ${transform.y}px) scale(${transform.k})`;
    });

  // Fit the whole tree if that leaves it readable; smallest limits how far to zoom out
  function fit(smallest) {
    const [left, right] = d3.extent(drawnNodes, (node) => node.x);
    const [top, bottom] = d3.extent(drawnNodes, (node) => node.y);
    const { clientWidth: width, clientHeight: height } = viewport;
    const whole = Math.min(width / (right - left + SPACING + 20), height / (bottom - top + 110), 1);
    const scale = Math.max(smallest, whole);
    // The person stays in view when the tree is too large to show at once
    const x = whole >= scale ? (left + right) / 2 : 0;
    const y = height / scale >= bottom - top + 110 ? (top + bottom) / 2 : 0;
    d3.select(viewport).call(zoom.transform,
      d3.zoomIdentity.translate(width / 2, height / 2).scale(scale).translate(-x, -y));
  }

  function center() {
    let id = "";
    try {
      id = decodeURIComponent(location.hash.slice(1));
    } catch { /* a malformed link: use the first person */ }
    focus = Object.hasOwn(persons, id) ? id : start;
    if (!focus) return;
    choices = new Map();
    const title = document.getElementById("tree-title");
    title.replaceChildren(persons[focus][NAME], " ", element("span", { className: "years" }, persons[focus][YEARS]));
    document.title = `${persons[focus][NAME]} · Tree`;
    render();
    fit(0.6);
  }

  d3.select(viewport).call(zoom).on("dblclick.zoom", null);
  viewport.querySelector(".controls").addEventListener("click", (event) => {
    const action = event.target.closest("[data-zoom]")?.dataset.zoom;
    if (action === "fit") fit(0.1);
    else if (action === "reset") center();
    else if (action) d3.select(viewport).transition().duration(200).call(zoom.scaleBy, action === "in" ? 1.4 : 1 / 1.4);
  });
  window.addEventListener("hashchange", center);
  center();
})();
