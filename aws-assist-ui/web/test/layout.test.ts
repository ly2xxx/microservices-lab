import test from "node:test";
import assert from "node:assert/strict";
import * as vm from "node:vm";
import { load, plain } from "./load.js";

const ctx = load("layout");
// A top-level const is in the script's scope, not a property of the context: read it by evaluating its name there.
const COLUMN_ORDER: string[] = plain(vm.runInContext("COLUMN_ORDER", ctx));

const graph = {
  nodes: [
    { id: "i-2", kind: "instance", label: "web-b" },
    { id: "lb-1", kind: "load_balancer", label: "front" },
    { id: "i-1", kind: "instance", label: "web-a" },
  ],
  edges: [
    { from: "lb-1", to: "i-1", label: "targets" },
    { from: "lb-1", to: "i-2" },
    { from: "lb-1", to: "gone" },
  ],
};

test("columns follow COLUMN_ORDER and are sorted by label", () => {
  const placed = plain(ctx.layout(graph));
  const kinds = placed.titles.map((title: { kind: string }) => title.kind);
  assert.deepEqual(kinds, ["load_balancer", "instance"]);
  assert.deepEqual(kinds, COLUMN_ORDER.filter((kind) => kinds.includes(kind)));
  assert.deepEqual(placed.nodes.map((node: { id: string }) => node.id), ["lb-1", "i-1", "i-2"]);
  const [front, a, b] = placed.nodes;
  assert.ok(a.x > front.x);
  assert.equal(a.x, b.x);
  assert.ok(b.y > a.y);
});

test("every edge joins two placed nodes", () => {
  const placed = plain(ctx.layout(graph));
  const ids = new Set(placed.nodes.map((node: { id: string }) => node.id));
  assert.equal(placed.edges.length, 2);
  for (const edge of placed.edges) {
    assert.ok(ids.has(edge.from) && ids.has(edge.to), edge.from + " -> " + edge.to);
  }
  assert.equal(placed.edges[0].label, "targets");
  assert.equal(placed.edges[1].label, "");
});

test("an empty graph lays out as 0 by 0", () => {
  const placed = plain(ctx.layout({ nodes: [], edges: [] }));
  assert.equal(placed.width, 0);
  assert.equal(placed.height, 0);
  assert.deepEqual(placed.nodes, []);
});

test("neighbours returns each neighbour once, in both directions", () => {
  const twice = { nodes: [], edges: [{ from: "a", to: "b" }, { from: "b", to: "a" }] };
  assert.deepEqual(plain(ctx.neighbours(twice, "a")), ["b"]);
  assert.deepEqual(plain(ctx.neighbours(twice, "b")), ["a"]);
  assert.deepEqual(plain(ctx.neighbours(graph, "lb-1")).sort(), ["gone", "i-1", "i-2"]);
  assert.deepEqual(plain(ctx.neighbours({ nodes: [] }, "a")), []);
});
