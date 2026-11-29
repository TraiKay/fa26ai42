import fs from "node:fs";
import path from "node:path";
import process from "node:process";

const frontendRoot = path.resolve(process.argv[2] ?? "");
const packagePath = path.join(frontendRoot, "package.json");
const lockPath = path.join(frontendRoot, "package-lock.json");

const readJson = (filePath) => JSON.parse(fs.readFileSync(filePath, "utf8"));

const packageJson = readJson(packagePath);
const packageLock = readJson(lockPath);
const lockRoot = packageLock.packages?.[""];

if (lockRoot === undefined) {
  throw new Error('package-lock.json thiếu packages[""]');
}

for (const section of ["dependencies", "devDependencies"]) {
  const expected = packageJson[section] ?? {};
  const locked = lockRoot[section] ?? {};
  const expectedNames = Object.keys(expected).sort();
  const lockedNames = Object.keys(locked).sort();

  if (JSON.stringify(expectedNames) !== JSON.stringify(lockedNames)) {
    throw new Error(`${section} trong package.json và package-lock.json không cùng danh sách`);
  }

  for (const dependencyName of expectedNames) {
    if (expected[dependencyName] !== locked[dependencyName]) {
      throw new Error(
        `Package lock lệch tại ${dependencyName}: package=${expected[dependencyName]}, lock=${locked[dependencyName]}`
      );
    }
  }
}

console.log("PASS frontend package-lock root dependencies");
