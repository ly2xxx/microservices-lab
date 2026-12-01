const { test, expect } = require("@playwright/test");

if (!process.env.BASE_URL) {
  throw new Error("BASE_URL environment variable must be set to the endpoint under test.");
}

const VIDEO_ID = process.env.VIDEO_ID || "5d9e690ad76fe06a3d7ae416";

test("streams the seeded video", async ({ request }) => {
  const response = await request.get(`/video?id=${VIDEO_ID}`);
  expect([200, 206]).toContain(response.status());
  expect(response.headers()["content-type"]).toMatch(/^video\//);
  const body = await response.body();
  expect(body.length).toBeGreaterThan(0);
});

test("404 for an unknown id", async ({ request }) => {
  const response = await request.get("/video?id=000000000000000000000000");
  expect(response.status()).toBe(404);
});
