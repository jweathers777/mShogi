// Type-check the real Rust fixture literals alongside the UI. Importing JSON
// directly widens the discriminants to string, and a type assertion skips them.
import { spawnSync } from "node:child_process";
import { mkdtempSync, readdirSync, readFileSync, rmSync, writeFileSync } from "node:fs";
import { join } from "node:path";
import { fileURLToPath } from "node:url";

const desktop = fileURLToPath(new URL("../", import.meta.url));
const fixtures = join(desktop, "src", "__fixtures__");
const temporary = mkdtempSync(join(desktop, "node_modules", ".mshogi-wire-"));
try {
  const files = [];
  for (const name of readdirSync(fixtures).filter(name => name.endsWith(".json")).sort()) {
    const type = name === "synthetic.json" ? "SyntheticSnapshot"
      : name.endsWith("-inspections.json") ? "MovementInspection[]"
      : name.endsWith("-inspection.json") ? "MovementInspection" : "GameSnapshot";
    const source = join(temporary, name + ".ts");
    const json = readFileSync(join(fixtures, name), "utf8");
    writeFileSync(source, `import type * as Session from "../../src/sessionTypes";\nexport const fixture: Session.${type} = ${json};\n`);
    files.push(source);
  }
  const project = join(temporary, "tsconfig.json");
  writeFileSync(project, JSON.stringify({
    extends: join(desktop, "tsconfig.json"),
    files,
  }));
  const result = spawnSync(process.execPath, [join(desktop, "node_modules/typescript/bin/tsc"), "--project", project], { stdio: "inherit" });
  if (result.error) throw result.error;
  process.exitCode = result.status ?? 1;
  if (result.status === 0) console.log(`Checked the UI and ${files.length} Rust desktop fixtures.`);
} finally {
  rmSync(temporary, { recursive: true, force: true });
}
