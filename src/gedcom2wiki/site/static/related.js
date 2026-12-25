// The relationships page: pick two people and see how they are related.
// The address holds both, "related.html#@I1@/@I2@", so that a result can be shared.
"use strict";

(() => {
  const tree = window.FAMILY_TREE;
  const { pageUrl, element, searchBox } = window.gedcom2wiki;
  const NAME = 0, YEARS = 1;
  const MAX_OTHERS = 4;

  const answer = document.getElementById("answer");
  const boxes = [...document.querySelectorAll("[data-person]")];
  const chosen = [null, null];

  const nameOf = (id) => tree.persons[id][NAME];
  const personLink = (id) => element("a", { href: pageUrl("persons", id) }, nameOf(id));

  function possessive(name) {
    return `${name}’s`;
  }

  function listOf(ids) {
    return ids.flatMap((id, i) => [i ? " and " : "", personLink(id)]);
  }

  function steps(path, shared = []) {
    const list = element("ol", { className: "path" });
    path.forEach((ids, i) => {
      if (i) {
        const relation = kinship.step(tree, path[i - 1], ids);
        list.append(element("li", {}, element("div", { className: "step" }, relation)));
      }
      const card = element("div", { className: "card" });
      card.classList.toggle("shared", shared.length > 0 && ids === shared);
      for (const id of ids) {
        card.append(element("div", {}, personLink(id), " ",
          element("span", { className: "years" }, tree.persons[id][YEARS])));
      }
      list.append(element("li", {}, card));
    });
    return list;
  }

  const sentence = (...parts) => element("p", { className: "lead" }, ...parts);

  function describe(a, b) {
    const result = kinship.relate(tree, a, b);
    if (result.same) return [sentence("That is the same person twice.")];

    const [closest, ...others] = result.blood;
    const parts = [];
    const is = [personLink(b), " is ", possessive(nameOf(a)), " "];
    if (result.spouse) {
      parts.push(sentence(...is, element("b", {}, result.spouse),
        ...(closest ? [" and also ", element("b", {}, closest.label)] : []), "."));
    } else if (closest) {
      parts.push(sentence(...is, element("b", {}, closest.label), "."));
    } else if (result.marriage) {
      const { label, of } = result.marriage;
      parts.push(of
        ? sentence(personLink(b), " is the ", element("b", {}, label), " of ",
          possessive(nameOf(a)), ` ${of.as}, `, personLink(of.id), ".")
        : sentence(...is, element("b", {}, label), "."));
    } else if (result.path) {
      parts.push(sentence("They share no ancestors in this tree, but are connected through marriages in ",
        element("b", {}, `${result.path.length - 1} steps`), "."));
    } else {
      return [sentence("Nothing in this tree connects ", personLink(a), " and ", personLink(b), ".")];
    }

    if (!closest) return result.path ? [...parts, steps(result.path)] : parts;
    if (closest.shared.length) {
      parts.push(element("p", {}, "Closest shared ancestors: ", ...listOf(closest.shared), "."));
    }
    parts.push(steps(closest.path, closest.shared));
    // Brothers and sisters share everyone further up, which says nothing new
    if (others.length && closest.up + closest.down > 2) {
      parts.push(element("h2", {}, "Also related as"));
      const list = element("ul", {}, ...others.slice(0, MAX_OTHERS).map((other) =>
        element("li", {}, other.label, ", through ", ...listOf(other.shared))));
      if (others.length > MAX_OTHERS) {
        list.append(element("li", {}, `and in ${others.length - MAX_OTHERS} more distant ways`));
      }
      parts.push(list);
    }
    return parts;
  }

  function show() {
    boxes.forEach((box, i) => {
      box.querySelector("input").value = chosen[i] ? nameOf(chosen[i]) : "";
    });
    const [a, b] = chosen;
    document.title = a && b
      ? `${nameOf(a)} and ${nameOf(b)} · Relationships`
      : "Relationships · Family Tree";
    answer.replaceChildren(...(a && b ? describe(a, b) : []));
    if (a && !b) boxes[1].querySelector("input").focus();
  }

  function read() {
    const ids = location.hash.slice(1).split("/").map((part) => {
      try {
        return decodeURIComponent(part);
      } catch {
        return ""; // a malformed link
      }
    });
    chosen.forEach((_, i) => {
      chosen[i] = Object.hasOwn(tree.persons, ids[i] ?? "") ? ids[i] : null;
    });
    show();
  }

  boxes.forEach((box, i) => {
    searchBox(box, {
      kinds: ["persons"],
      onChoose: ({ id }) => {
        chosen[i] = id;
        location.hash = chosen.map((person) => encodeURIComponent(person ?? "")).join("/");
      },
    });
    box.querySelector("input").addEventListener("focus", (event) => event.target.select());
  });
  window.addEventListener("hashchange", read);
  read();
})();
