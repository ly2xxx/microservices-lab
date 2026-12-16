import test from "node:test";
import assert from "node:assert/strict";
import { load } from "./load.js";

const ctx = load("accounts");

test("whoLabel names a learner", () => {
  assert.equal(ctx.whoLabel({ name: "learner", admin: false }), "learner");
});

test("whoLabel says admin for an admin", () => {
  assert.equal(ctx.whoLabel({ name: "admin", admin: true }), "admin");
  assert.equal(ctx.whoLabel({ name: "victor", admin: true }), "admin");
});

test("whoLabel logged out is empty", () => {
  assert.equal(ctx.whoLabel(null), "");
});

test("whoLabel with an empty name is empty", () => {
  assert.equal(ctx.whoLabel({ name: "", admin: false }), "");
});

test("tokenMessage shows the token once, with the learner's name", () => {
  const text = ctx.tokenMessage("learner", "t0k3n");
  assert.ok(text.length > 0);
  assert.ok(text.includes("t0k3n"));
  assert.equal(text, "New token for learner (shown once, give it to them now): t0k3n");
});
