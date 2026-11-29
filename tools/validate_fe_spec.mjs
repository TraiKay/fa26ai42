import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const root=path.resolve(path.dirname(fileURLToPath(import.meta.url)),"..");
const spec=fs.readFileSync(path.join(root,"FE_SPEC.md"),"utf8");
const normalize=text=>text.replaceAll("\r\n","\n").trimEnd();
const pattern=/^### A\.\d+ (frontend\/[^\r\n]+)\r?\n\r?\n~~~[^\r\n]*\r?\n([\s\S]*?)\r?\n~~~/gm;
let count=0;
for(const match of spec.matchAll(pattern)) {
  const file=path.resolve(root,match[1]);
  if(!file.startsWith(root+path.sep)) throw new Error("Unsafe foundation path");
  if(normalize(fs.readFileSync(file,"utf8"))!==normalize(match[2])) throw new Error(`Outdated frozen source: ${match[1]}`);
  count++;
}
if(count!==15) throw new Error(`Expected 15 frozen sources, found ${count}`);
console.log("PASS FE_SPEC: 15 frozen sources match the current code");
