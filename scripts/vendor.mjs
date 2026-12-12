// Copy the browser libraries from node_modules to static/vendor (committed),
// so the app runs without a CDN and without Node at runtime.
import { copyFileSync, mkdirSync, readFileSync, writeFileSync } from "node:fs";

const files = {
  "htmx.org/dist/htmx.min.js": "htmx.min.js",
  "sortablejs/Sortable.min.js": "Sortable.min.js",
  "chart.js/dist/chart.umd.min.js": "chart.umd.min.js",
  "@fontsource-variable/inter/files/inter-latin-wght-normal.woff2": "inter-latin-wght-normal.woff2",
  "@fontsource-variable/inter/files/inter-latin-ext-wght-normal.woff2":
    "inter-latin-ext-wght-normal.woff2",
};

mkdirSync("static/vendor", { recursive: true });
for (const [source, target] of Object.entries(files)) {
  const dest = `static/vendor/${target}`;
  if (target.endsWith(".js")) {
    // Source maps are not shipped; a dangling reference breaks collectstatic's manifest.
    const code = readFileSync(`node_modules/${source}`, "utf8");
    writeFileSync(dest, code.replace(/\n?\/\/# sourceMappingURL=\S+\s*$/, "\n"));
  } else {
    copyFileSync(`node_modules/${source}`, dest);
  }
  console.log(`static/vendor/${target}`);
}
