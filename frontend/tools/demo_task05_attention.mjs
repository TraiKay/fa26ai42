import fs from "node:fs/promises";
import path from "node:path";
import { randomUUID } from "node:crypto";
import { fileURLToPath } from "node:url";

const frontend=path.resolve(path.dirname(fileURLToPath(import.meta.url)),"..");
const runtime=(await fs.readFile(path.join(frontend,".runtime/task05-preview-current.txt"),"utf8")).replace(/^\uFEFF/,"").trim();
const manifest=JSON.parse((await fs.readFile(path.join(runtime,"preview.json"),"utf8")).replace(/^\uFEFF/,""));
if(manifest.api_url !== "http://127.0.0.1:18005" || manifest.schema !== `browser_${manifest.run_id}` || !/^[a-f0-9]{32}$/.test(manifest.run_id))
  throw new Error("Chỉ chạy với preview test Task 5 local.");
const level=process.argv[2] || "CRITICAL";
if(!["HIGH","CRITICAL"].includes(level)) throw new Error("Chọn HIGH hoặc CRITICAL.");
const template=JSON.parse(await fs.readFile(path.join(frontend,"../docs/contracts/examples/event-start-v1.json"),"utf8"));
for(let index=0;index<3;index++) {
  const payload=structuredClone(template),now=new Date().toISOString();
  payload.event_id=randomUUID();payload.canonical_track_id=`${randomUUID()}:8`;
  payload.dedup_key=`${payload.camera_id}:${payload.roi_id}:${payload.event_type}:${payload.canonical_track_id}`;
  payload.timestamps={started_at:now,last_observed_at:now,ended_at:null};
  const score=level === "CRITICAL" ? 90 : 70;
  payload.risk={score,level,factors:{base:score,duration_bonus:0}};
  payload.media={snapshot_path:null,clip_path:null};
  const response=await fetch(`${manifest.api_url}/_e2e/policy-event`,{method:"POST",headers:{"Content-Type":"application/json","X-E2E-Run":manifest.run_id},body:JSON.stringify(payload)});
  if(!response.ok) throw new Error(`Test API returned ${response.status}`);
}
console.log(`Đã tạo 3 lần ${level} trong DB test Task 5. Đây là dữ liệu tổng hợp, không gửi cảnh báo ngoài.`);
