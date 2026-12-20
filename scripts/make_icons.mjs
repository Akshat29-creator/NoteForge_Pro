// Reproducible Lucide (ISC) icon builder for NoteForge Pro README & docs.
// Outputs 24x24, stroke-width 1.75 SVGs under docs/assets/icons/{light,dark}/ plus LICENSE-icons.txt.
import fs from "node:fs";
import path from "node:path";

const srcDir = process.env.LUCIDE_ICONS_DIR || "/tmp/lu/node_modules/lucide-static/icons";
const licenseSrc = process.env.LUCIDE_LICENSE || "/tmp/lu/node_modules/lucide-static/LICENSE";
const outRoot = process.env.OUT_DIR || "/out";

const LIGHT_INK = "#1F1E1D";
const DARK_INK = "#ECE9E1";

const ICON_MAP = {
  upload: ["upload"],
  brain: ["brain"],
  workflow: ["workflow"],
  ruler: ["ruler"],
  palette: ["palette"],
  "file-text": ["file-text"],
  image: ["image"],
  code: ["code"],
  shield: ["shield"],
  lock: ["lock"],
  database: ["database"],
  container: ["container", "box"],
  server: ["server"],
  gauge: ["gauge"],
  flask: ["flask-conical"],
  users: ["users"],
  settings: ["settings"],
  terminal: ["terminal"],
  book: ["book-open", "book"],
  "git-branch": ["git-branch"],
  "check-circle": ["circle-check", "check-circle"],
  "alert-triangle": ["triangle-alert", "alert-triangle"],
};

fs.mkdirSync(path.join(outRoot, "light"), { recursive: true });
fs.mkdirSync(path.join(outRoot, "dark"), { recursive: true });
fs.copyFileSync(licenseSrc, path.join(outRoot, "LICENSE-icons.txt"));

let count = 0;
for (const [alias, cands] of Object.entries(ICON_MAP)) {
  const hit = cands.find((n) => fs.existsSync(path.join(srcDir, `${n}.svg`)));
  if (!hit) {
    throw new Error(`Missing Lucide icon for alias '${alias}' (tried ${cands.join(", ")})`);
  }
  let svg = fs.readFileSync(path.join(srcDir, `${hit}.svg`), "utf8");
  svg = svg
    .replace(/<!--[\s\S]*?-->/g, "")
    .replace(/class="[^"]*"\s*/g, "")
    .replace(/width="[^"]*"/g, 'width="24"')
    .replace(/height="[^"]*"/g, 'height="24"')
    .replace(/stroke-width="[^"]*"/g, 'stroke-width="1.75"')
    .trim();
  fs.writeFileSync(path.join(outRoot, "light", `${alias}.svg`), svg.replace(/stroke="currentColor"/g, `stroke="${LIGHT_INK}"`) + "\n");
  fs.writeFileSync(path.join(outRoot, "dark", `${alias}.svg`), svg.replace(/stroke="currentColor"/g, `stroke="${DARK_INK}"`) + "\n");
  count++;
}
console.log(`Generated ${count} light + ${count} dark Lucide icons + LICENSE-icons.txt`);
