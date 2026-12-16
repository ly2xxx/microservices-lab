// Inline the compiled page script into the template (index.html beside this file) and write the served page,
// aws-assist-ui/index.html. `node build.mjs --check` writes nothing: it exits 1 when that page differs from a fresh build.
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

// Global scripts (no import/export), joined in this order into the page's one <script>; main wires the DOM, so last.
const ORDER = ["errors", "layout", "tutor", "accounts", "drawers", "main"];

const here = dirname(fileURLToPath(import.meta.url));
const target = join(here, "..", "index.html");
const scripts = ORDER.map((name) => readFileSync(join(here, "dist", `${name}.js`), "utf8").replace(/^"use strict";\r?\n/, ""));
const app = '"use strict";\n' + scripts.join("\n") + "\n";
// A replacer function, so "$" in the code is copied literally (a string replacement would expand $&, $1 and so on).
const page = readFileSync(join(here, "index.html"), "utf8").replace("/*@app*/", () => app);

if (process.argv.includes("--check")) {
  let committed = null;
  try {
    committed = readFileSync(target, "utf8");
  } catch {
    // no page yet: it differs
  }
  if (committed !== page) {
    console.error("aws-assist-ui/index.html is not the build of aws-assist-ui/web: run npm --prefix aws-assist-ui/web run build");
    process.exit(1);
  }
  console.log("aws-assist-ui/index.html matches the build");
} else {
  writeFileSync(target, page);
  console.log("wrote aws-assist-ui/index.html");
}
