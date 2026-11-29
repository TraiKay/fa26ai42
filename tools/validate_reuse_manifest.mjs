import crypto from "node:crypto";
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const scriptDir = path.dirname(fileURLToPath(import.meta.url));
const repositoryRoot = path.resolve(scriptDir, "..", "..");
const manifestPath = path.join(
  repositoryRoot,
  "reuse_project",
  "docs",
  "reuse-manifest-task-02.json",
);
const manifest = JSON.parse(fs.readFileSync(manifestPath, "utf8"));
const failures = [];

function sha256(filePath) {
  return crypto.createHash("sha256").update(fs.readFileSync(filePath)).digest("hex").toUpperCase();
}

function checkFile(relativePath, expectedHash, label) {
  const absolutePath = path.join(repositoryRoot, relativePath);
  if (!fs.existsSync(absolutePath)) {
    failures.push(`${label} missing: ${relativePath}`);
    return;
  }
  const actualHash = sha256(absolutePath);
  if (actualHash !== expectedHash) {
    failures.push(`${label} hash mismatch: ${relativePath}`);
  }
}

const seenSources = new Set();
const seenDestinations = new Set();
for (const entry of manifest.entries) {
  if (seenSources.has(entry.source)) failures.push(`duplicate source: ${entry.source}`);
  if (seenDestinations.has(entry.destination)) failures.push(`duplicate destination: ${entry.destination}`);
  seenSources.add(entry.source);
  seenDestinations.add(entry.destination);
  checkFile(entry.source, entry.source_sha256, "source");
  checkFile(entry.destination, entry.destination_sha256, "destination");
}
for (const entry of manifest.excluded_sources) {
  checkFile(entry.source, entry.source_sha256, "excluded source");
}

const forbiddenImport = /(?:^|\n)\s*(?:from|import)\s+(?:src|core|utils|engines|output|pages)(?:\.|\s|$)/m;
const forbiddenTrafficTerm = /wrong_lane|wrong_way|u-?turn|license[_ ]?plate|\bocr\b|\balpr\b|lane_control|direction_control|person_moto|red_light|green_light/i;

const task02PythonFiles = manifest.entries
  .map((entry) => path.join(repositoryRoot, entry.destination))
  .filter((filePath) => filePath.endsWith(".py"));

for (const filePath of task02PythonFiles) {
  const source = fs.readFileSync(filePath, "utf8");
  const relativePath = path.relative(repositoryRoot, filePath);
  if (forbiddenImport.test(source)) failures.push(`old-project import in ${relativePath}`);
  if (forbiddenTrafficTerm.test(source)) failures.push(`excluded traffic scope in ${relativePath}`);
  if (/sys\.path/.test(source)) failures.push(`sys.path mutation in ${relativePath}`);
}

if (manifest.entries.length !== 14) {
  failures.push(`expected 14 reused entries, found ${manifest.entries.length}`);
}
if (manifest.excluded_sources.length !== 1) {
  failures.push(`expected one explicitly excluded test, found ${manifest.excluded_sources.length}`);
}

if (failures.length > 0) {
  console.error(`FAILED ${failures.length} reuse-manifest check(s):`);
  for (const failure of failures) console.error(`- ${failure}`);
  process.exitCode = 1;
} else {
  console.log(`PASS reuse manifest: ${manifest.entries.length} destinations, ${manifest.excluded_sources.length} explicit exclusion`);
  console.log("PASS destination hashes and old-project isolation");
}
