// Run by test_kinship.py
"use strict";

const assert = require("node:assert/strict");
const { test } = require("node:test");
const { relate, step } = require("../src/gedcom2wiki/site/static/kinship.js");

// Build a tree from families written as "father mother > child child". Names that start
// with a small letter are women; "?" is an unknown parent.
function treeOf(...lines) {
  const tree = { persons: {}, families: {} };
  const person = (id) => {
    tree.persons[id] ??= [id, "", [], [], id[0] === id[0].toLowerCase() ? "F" : "M", ""];
    return tree.persons[id];
  };
  lines.forEach((line, i) => {
    const [parents, children = ""] = line.split(">").map((side) => side.trim().split(" ").filter((id) => id && id !== "?"));
    for (const id of parents) person(id)[3].push(`F${i}`);
    for (const id of children) person(id)[2].push(`F${i}`);
    tree.families[`F${i}`] = [line, parents, [...children], null];
  });
  return tree;
}

const label = (tree, a, b) => relate(tree, a, b).blood[0]?.label;

//          Adam eve
//      Ben          cat            (and Dan, by Adam and zoe)
//   Fred  gina      Hal
//   ida   Jack      kim
//   Leo             Max
const TREE = treeOf(
  "Adam eve > Ben cat",
  "Adam zoe > Dan",
  "Ben ann > Fred gina",
  "Bob cat > Hal",
  "Fred fay > ida",
  "Gus gina > Jack",
  "Hal hue > kim",
  "Ike ida > Leo",
  "Ken kim > Max",
  "Dan dot > Tom",
);

test("direct lines", () => {
  assert.equal(label(TREE, "Fred", "Ben"), "father");
  assert.equal(label(TREE, "Fred", "eve"), "grandmother");
  assert.equal(label(TREE, "ida", "Adam"), "great-grandfather");
  assert.equal(label(TREE, "Leo", "eve"), "great-great-grandmother");
  assert.equal(label(TREE, "eve", "Fred"), "grandson");
  assert.equal(label(TREE, "Adam", "ida"), "great-granddaughter");
});

test("many generations are counted", () => {
  const line = treeOf("A > B", "B > C", "C > D", "D > E", "E > F", "F > G");
  assert.equal(label(line, "G", "A"), "4× great-grandfather");
});

test("brothers and sisters", () => {
  assert.equal(label(TREE, "Ben", "cat"), "sister");
  assert.equal(label(TREE, "cat", "Ben"), "brother");
  assert.equal(label(TREE, "Ben", "Dan"), "half-brother");
  assert.deepEqual(relate(TREE, "Ben", "cat").blood[0].shared, ["Adam", "eve"]);
  assert.deepEqual(relate(TREE, "Ben", "Dan").blood[0].shared, ["Adam"]);
});

test("one known parent does not make half-siblings", () => {
  assert.equal(label(treeOf("A ? > B c"), "B", "c"), "sister");
});

test("aunts, uncles, nieces and nephews", () => {
  assert.equal(label(TREE, "Fred", "cat"), "aunt");
  assert.equal(label(TREE, "ida", "cat"), "great-aunt");
  assert.equal(label(TREE, "Leo", "cat"), "great-great-aunt");
  assert.equal(label(TREE, "cat", "Fred"), "nephew");
  assert.equal(label(TREE, "cat", "ida"), "great-niece");
  assert.equal(label(TREE, "Fred", "Dan"), "half-uncle");
});

test("cousins", () => {
  assert.equal(label(TREE, "Fred", "Hal"), "first cousin");
  assert.equal(label(TREE, "ida", "kim"), "second cousin");
  assert.equal(label(TREE, "Leo", "Max"), "third cousin");
  assert.equal(label(TREE, "Fred", "kim"), "first cousin once removed");
  assert.equal(label(TREE, "kim", "Fred"), "first cousin once removed");
  assert.equal(label(TREE, "Fred", "Max"), "first cousin twice removed");
  assert.equal(label(TREE, "Fred", "Tom"), "half-first cousin");
});

test("the path goes up to the shared ancestors and down again", () => {
  const { path } = relate(TREE, "ida", "Hal").blood[0];
  assert.deepEqual(path, [["ida"], ["Fred"], ["Ben"], ["Adam", "eve"], ["cat"], ["Hal"]]);
  const steps = path.slice(1).map((group, i) => step(TREE, path[i], group));
  assert.deepEqual(steps, ["father", "father", "parents", "daughter", "son"]);
});

test("the closest relation comes first", () => {
  // X and y are first cousins through A, and second cousins through Q
  const tree = treeOf("A b > C D", "Q r > S T", "S > e", "T > f", "C e > X", "D f > y");
  const { blood } = relate(tree, "X", "y");
  assert.deepEqual(blood.map((r) => r.label), ["first cousin", "second cousin"]);
  assert.deepEqual(blood[1].shared, ["Q", "r"]);
});

test("marriages", () => {
  assert.equal(relate(TREE, "Ben", "ann").spouse, "wife");
  const inLaw = (a, b) => relate(TREE, a, b).marriage;
  assert.equal(inLaw("ann", "eve").label, "mother-in-law");
  assert.equal(inLaw("ann", "cat").label, "sister-in-law");
  assert.equal(inLaw("Adam", "ann").label, "daughter-in-law");
  assert.equal(inLaw("cat", "ann").label, "sister-in-law");
  assert.equal(inLaw("Ben", "zoe").label, "stepmother");
  assert.equal(inLaw("zoe", "Ben").label, "stepson");
  assert.equal(inLaw("zoe", "Fred").label, "step-grandson");
  assert.deepEqual(inLaw("ann", "Hal").of, { id: "Ben", as: "husband" });
  assert.equal(inLaw("ann", "Hal").label, "nephew");
  assert.deepEqual(inLaw("Hal", "ann").of, { id: "Ben", as: "uncle" });
  assert.equal(inLaw("Hal", "ann").label, "wife");
});

test("distant connections and strangers", () => {
  const far = relate(TREE, "fay", "hue");
  assert.equal(far.marriage, null);
  assert.equal(far.path.at(0)[0], "fay");
  assert.equal(far.path.at(-1)[0], "hue");
  const strangers = relate(treeOf("A > B", "C > D"), "A", "D");
  assert.equal(strangers.path, null);
  assert.equal(relate(TREE, "Ben", "Ben").same, true);
});

test("loops in the data end", () => {
  const loop = treeOf("A > B", "B > A", "B > C");
  assert.equal(label(loop, "C", "A"), "grandfather");
  assert.equal(label(loop, "A", "B"), "father");
});
