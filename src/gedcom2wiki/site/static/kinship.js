// How two people are related. Only logic, so that it can be tested without a browser.
"use strict";

const kinship = (() => {
  const FAMC = 2, FAMS = 3, SEX = 4; // fields of a person
  const PARENTS = 1, CHILDREN = 2; // fields of a family

  const parentsOf = (tree, id) => tree.persons[id][FAMC].flatMap((f) => tree.families[f][PARENTS]);
  const childrenOf = (tree, id) => tree.persons[id][FAMS].flatMap((f) => tree.families[f][CHILDREN]);
  const spousesOf = (tree, id) => [...new Set(
    tree.persons[id][FAMS].flatMap((f) => tree.families[f][PARENTS]).filter((other) => other !== id),
  )];

  // Everyone above a person: ID -> [generations up, the child they were reached by].
  // Going up one generation at a time finds the shortest way, and ignores loops.
  function ancestors(tree, id) {
    const found = new Map([[id, [0, null]]]);
    for (const [current, [distance]] of found) {
      for (const parent of parentsOf(tree, current)) {
        if (!found.has(parent)) found.set(parent, [distance + 1, current]);
      }
    }
    return found;
  }

  // From the person whose ancestors these are up to one of those ancestors
  function lineTo(found, ancestor) {
    const line = [];
    for (let id = ancestor; id !== null; id = found.get(id)[1]) line.unshift(id);
    return line;
  }

  // Every way in which two people share ancestors, the closest first:
  // { up, down, half, shared, path }, where up and down are the generations from the
  // shared ancestors to each person, and path is a list of groups of IDs.
  function bloodRelations(tree, a, b) {
    const above = { a: ancestors(tree, a), b: ancestors(tree, b) };
    if (above.a.has(b)) return [direct(lineTo(above.a, b), true)];
    if (above.b.has(a)) return [direct(lineTo(above.b, a), false)];

    // Two lines only meet at an ancestor if they come from different children there
    const meetings = new Map();
    for (const ancestor of above.a.keys()) {
      if (!above.b.has(ancestor)) continue;
      const children = [...new Set(childrenOf(tree, ancestor))];
      let best = null;
      for (const x of children) {
        for (const y of children) {
          if (x === y || !above.a.has(x) || !above.b.has(y)) continue;
          const up = above.a.get(x)[0] + 1, down = above.b.get(y)[0] + 1;
          if (!best || up + down < best.up + best.down) best = { x, y, up, down };
        }
      }
      if (!best) continue;
      const key = `${best.x} ${best.y}`; // both parents of the same children are one way
      if (meetings.has(key)) meetings.get(key).shared.push(ancestor);
      else meetings.set(key, { ...best, shared: [ancestor] });
    }
    return [...meetings.values()]
      .sort((p, q) => p.up + p.down - q.up - q.down)
      .map(({ x, y, up, down, shared }) => ({
        up,
        down,
        shared,
        half: !tree.persons[x][FAMC].some((f) => tree.persons[y][FAMC].includes(f)),
        path: [
          ...lineTo(above.a, x).map((id) => [id]),
          shared,
          ...lineTo(above.b, y).reverse().map((id) => [id]),
        ],
      }));
  }

  function direct(line, upward) {
    const generations = line.length - 1;
    return {
      up: upward ? generations : 0,
      down: upward ? 0 : generations,
      shared: [],
      half: false,
      path: (upward ? line : line.reverse()).map((id) => [id]),
    };
  }

  const WORDS = {
    parent: { M: "father", F: "mother" },
    child: { M: "son", F: "daughter" },
    sibling: { M: "brother", F: "sister" },
    spouse: { M: "husband", F: "wife" },
    "aunt or uncle": { M: "uncle", F: "aunt" },
    "niece or nephew": { M: "nephew", F: "niece" },
  };
  const word = (kind, sex) => WORDS[kind][sex] ?? kind;
  const ORDINALS = ["", "first", "second", "third", "fourth", "fifth", "sixth", "seventh", "eighth", "ninth"];

  function ordinal(n) {
    if (n < ORDINALS.length) return ORDINALS[n];
    const teen = n % 100 > 10 && n % 100 < 14;
    return `${n}${teen ? "th" : ["th", "st", "nd", "rd"][n % 10] ?? "th"}`;
  }

  function great(count, rest) {
    if (count > 3) return `${count}× great-${rest}`;
    return "great-".repeat(count) + rest;
  }

  // What the second person is to the first, such as "great-aunt"
  function name({ up, down, half }, sex) {
    const prefix = half ? "half-" : "";
    if (up === 0 && down === 0) return "same person";
    if (down === 0 || up === 0) {
      const generations = up + down;
      const base = word(down === 0 ? "parent" : "child", sex);
      return generations === 1 ? base : great(generations - 2, `grand${base}`);
    }
    if (up === 1 && down === 1) return prefix + word("sibling", sex);
    if (down === 1) return prefix + great(up - 2, word("aunt or uncle", sex));
    if (up === 1) return prefix + great(down - 2, word("niece or nephew", sex));
    const removed = Math.abs(up - down);
    const times = ["", " once removed", " twice removed"][removed] ?? ` ${removed} times removed`;
    return `${prefix}${ordinal(Math.min(up, down) - 1)} cousin${times}`;
  }

  const stepRelative = (label, generations) => `step${generations > 1 ? "-" : ""}${label}`;

  // Through one marriage: a relative of the first person's spouse, or the spouse of a
  // relative. Returns { label, of, path }: "husband" of the person "of", or a plain label
  // such as "mother-in-law" without one.
  function byOneMarriage(tree, a, b) {
    const sex = tree.persons[b][SEX];
    const found = [];
    for (const spouse of spousesOf(tree, a)) {
      const [relation] = bloodRelations(tree, spouse, b);
      if (!relation) continue;
      const { up, down } = relation;
      const inLaw = (up === 1 && down <= 1);
      const label = name(relation, sex);
      found.push({
        size: up + down,
        label: inLaw ? `${label}-in-law` : up === 0 ? stepRelative(label, down) : label,
        of: inLaw || up === 0 ? null : { id: spouse, as: word("spouse", tree.persons[spouse][SEX]) },
        path: [[a], ...relation.path],
      });
    }
    for (const spouse of spousesOf(tree, b)) {
      const [relation] = bloodRelations(tree, a, spouse);
      if (!relation) continue;
      const { up, down } = relation;
      const inLaw = down === 1 && up <= 1;
      const stepParent = up === 1 && down === 0;
      let label = word("spouse", sex);
      if (inLaw) label = `${name(relation, sex)}-in-law`;
      if (stepParent) label = stepRelative(word("parent", sex), 1);
      found.push({
        size: up + down,
        label,
        of: inLaw || stepParent ? null : { id: spouse, as: name(relation, tree.persons[spouse][SEX]) },
        path: [...relation.path, [b]],
      });
    }
    return found.sort((p, q) => p.size - q.size)[0] ?? null;
  }

  // The fewest steps between two people by any mix of parents, children and spouses
  function shortestPath(tree, a, b) {
    const cameFrom = new Map([[a, null]]);
    for (const id of cameFrom.keys()) {
      if (id === b) {
        const path = [];
        for (let step = b; step !== null; step = cameFrom.get(step)) path.unshift([step]);
        return path;
      }
      const near = [...parentsOf(tree, id), ...childrenOf(tree, id), ...spousesOf(tree, id)];
      for (const other of near) if (!cameFrom.has(other)) cameFrom.set(other, id);
    }
    return null;
  }

  // What the next group on a path is to the one before it: "mother", "sons"...
  function step(tree, from, to) {
    const kinds = [
      ["parent", (x, y) => parentsOf(tree, x).includes(y)],
      ["child", (x, y) => childrenOf(tree, x).includes(y)],
      ["spouse", (x, y) => spousesOf(tree, x).includes(y)],
    ];
    const [kind] = kinds.find(([, matches]) => from.some((x) => to.every((y) => matches(x, y)))) ?? [];
    if (!kind) return "";
    return to.length > 1 ? `${kind}s` : word(kind, tree.persons[to[0]][SEX]);
  }

  // Everything to say about two people:
  // { same, spouse, blood: [{ label, ... }], marriage: { label, of, path }, path }
  function relate(tree, a, b) {
    if (a === b) return { same: true, blood: [] };
    const sex = tree.persons[b][SEX];
    const spouse = spousesOf(tree, a).includes(b) ? word("spouse", sex) : null;
    const blood = bloodRelations(tree, a, b).map((r) => ({ ...r, label: name(r, sex) }));
    if (spouse || blood.length) return { spouse, blood };
    const marriage = byOneMarriage(tree, a, b);
    return { blood, marriage, path: marriage ? marriage.path : shortestPath(tree, a, b) };
  }

  return { relate, step, spousesOf };
})();

if (typeof module !== "undefined") module.exports = kinship;
