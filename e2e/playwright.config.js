module.exports = {
  testDir: "./tests",
  timeout: 60_000,
  retries: 1,
  outputDir: "test-results",
  reporter: [["list"], ["html", { open: "never", outputFolder: "playwright-report" }]],
  use: { baseURL: process.env.BASE_URL },
};
