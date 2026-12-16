import test from "node:test";
import assert from "node:assert/strict";
import { load, plain } from "./load.js";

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

const SESSION_ENDED = "Your session ended. Log in again.";

test("identityChip returns null without an identity", () => {
  assert.equal(ctx.identityChip(null, ""), null);
  assert.equal(ctx.identityChip({ name: null, admin: false }, ""), null);
  assert.equal(ctx.identityChip({ name: null, admin: false }, "bob"), null);
});

test("identityChip names learner admin viewing and machine credential", () => {
  assert.deepEqual(plain(ctx.identityChip({ name: "alice", admin: false }, "")),
    { name: "alice", role: "Learner", readOnly: false });
  assert.deepEqual(plain(ctx.identityChip({ name: "victor", admin: true }, "")),
    { name: "victor", role: "Admin", readOnly: false });
  assert.deepEqual(plain(ctx.identityChip({ name: "victor", admin: true }, "bob")),
    { name: "victor", role: "Viewing as bob (read-only)", readOnly: true });
  assert.deepEqual(plain(ctx.identityChip({ name: null, admin: true }, "")),
    { name: "admin", role: "Admin", readOnly: false });
  // a learner's own view-as choice means nothing: they only ever see themselves
  assert.deepEqual(plain(ctx.identityChip({ name: "alice", admin: false }, "bob")),
    { name: "alice", role: "Learner", readOnly: false });
});

test("loginMessage only ends an active session", () => {
  assert.equal(ctx.loginMessage({ name: "alice", admin: false }, 401), SESSION_ENDED);
  assert.equal(ctx.loginMessage(null, 401), "");
  assert.equal(ctx.loginMessage({ name: "alice", admin: false }, 200), "");
});

test("roleLabel", () => {
  assert.equal(ctx.roleLabel("admin"), "Admin");
  assert.equal(ctx.roleLabel("learner"), "Learner");
  assert.equal(ctx.roleLabel(null), "Learner");
  assert.equal(ctx.roleLabel(undefined), "Learner");
});

test("isOwnRow", () => {
  assert.equal(ctx.isOwnRow({ name: "victor", admin: true }, { name: "victor" }), true);
  assert.equal(ctx.isOwnRow({ name: "victor", admin: true }, { name: "bob" }), false);
  assert.equal(ctx.isOwnRow({ name: null, admin: true }, { name: "admin" }), false);
  assert.equal(ctx.isOwnRow({ name: "alice", admin: false }, { name: "alice" }), false);
});
