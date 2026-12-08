// Publish dist/ to the gh-pages branch. Works from a temporary folder because
// long project paths break git on Windows.
import { execFileSync } from "node:child_process";
import { cpSync, mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const remote = execFileSync("git", ["remote", "get-url", "origin"], { encoding: "utf8" }).trim();
const folder = mkdtempSync(join(tmpdir(), "pages-"));
const git = (...args) => execFileSync("git", args, { cwd: folder, stdio: "inherit" });

try {
  cpSync("dist", folder, { recursive: true });
  writeFileSync(join(folder, ".nojekyll"), "");
  git("init", "-q", "-b", "gh-pages");
  git("add", "-A");
  git("commit", "-q", "-m", "Publish dashboard");
  // gh-pages holds only the latest build, so it is replaced each time.
  git("push", "-q", "--force", remote, "gh-pages");
} finally {
  rmSync(folder, { recursive: true, force: true });
}
