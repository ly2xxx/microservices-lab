import test from "node:test";
import assert from "node:assert/strict";
import { load } from "./load.js";

const ctx = load("errors");

test("errorText includes a request id", () => {
  const text = ctx.errorText({ message: "boom", request_id: "req-1" });
  assert.match(text, /boom/);
  assert.match(text, /req-1/);
  assert.equal(text, "boom (request req-1)");
});

test("errorText without a request id is the message", () => {
  assert.equal(ctx.errorText({ message: "boom" }), "boom");
});

test("errorText accepts a thrown string", () => {
  assert.equal(ctx.errorText("boom"), "boom");
});

test("errorText accepts null", () => {
  assert.equal(typeof ctx.errorText(null), "string");
  assert.equal(ctx.errorText(null), "");
});

test("learnerListError returns a message", () => {
  const text = ctx.learnerListError({ message: "no", status: 401 });
  assert.equal(typeof text, "string");
  assert.equal(text, "Could not load learners: no");
});
