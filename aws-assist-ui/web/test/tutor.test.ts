import test from "node:test";
import assert from "node:assert/strict";
import { load } from "./load.js";

const ctx = load("tutor");

test("a learner sees their own chat", () => {
  assert.equal(ctx.chatVisible({ name: "learner", admin: false }, null), true);
});

test("an admin with a view-as name sees that learner's chat", () => {
  assert.equal(ctx.chatVisible({ name: "admin", admin: true }, "learner"), true);
});

test("an admin without a view-as name sees no chat", () => {
  assert.equal(ctx.chatVisible({ name: "admin", admin: true }, null), false);
  assert.equal(ctx.chatVisible({ name: "admin", admin: true }, ""), false);
});

test("nobody logged in sees no chat", () => {
  assert.equal(ctx.chatVisible(null, "learner"), false);
});
