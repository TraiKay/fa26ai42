import fs from "node:fs/promises";
import path from "node:path";
import { chromium,expect } from "@playwright/test";

const stage=process.argv[2] || "baseline";
if(!["baseline","final"].includes(stage)) throw Error("Use baseline or final");
const pointer=stage === "baseline" ? "task05" : "task06";
const runtime=(await fs.readFile(`.runtime/${pointer}-preview-current.txt`,"utf8")).replace(/^\uFEFF/,"").trim();
const manifest=JSON.parse((await fs.readFile(path.join(runtime,"preview.json"),"utf8")).replace(/^\uFEFF/,""));
if(!["http://127.0.0.1:15185","http://127.0.0.1:15186"].includes(manifest.url)) throw Error("Only isolated local previews");
const browser=await chromium.launch({channel:"chrome"});
const samples=[];
try {
  for(const size of [200,500,1000]) {
    const page=await browser.newPage({viewport:{width:1600,height:1080}}),errors=[];
    page.on("pageerror",error=>errors.push(error.message));
    await page.goto(manifest.url+"/login");await page.getByLabel("Tên đăng nhập").fill(manifest.username);
    await page.getByLabel("Mật khẩu").fill(manifest.test_password);await page.getByRole("button",{name:"Đăng nhập",exact:true}).click();
    await expect(page.getByRole("heading",{name:"Tổng quan",exact:true})).toBeVisible();
    const base=await page.evaluate(async()=>{
      const token=sessionStorage.getItem("fa26ai42.access_token");
      const headers={Authorization:`Bearer ${token}`};
      const list=await (await fetch("/api/v1/events/groups?chip=all",{headers})).json();
      return (await fetch(`/api/v1/events/groups/${list.items[0].group_id}`,{headers})).json();
    });
    let revision=1;
    const requests=[];page.on("request",request=>{if(request.url().includes("/events/groups?")) requests.push(new URL(request.url()).search);});
    const rows=Array.from({length:size},(_,i)=>({...base,group_id:`perf-${i}`,requested_group_id:`perf-${i}`,representative_event_id:base.representative_event.event_id,
      pending_count:1,event_count:1,risk_level:"HIGH",fresh_active_count:0,active_count:0,ongoing_risk_level:null,
      first_started_at:"2026-10-28T04:10:00Z",last_started_at:"2026-10-28T04:10:00Z",roi_name:`Vùng thử ${i}`}));
    await page.route("**/events/groups?*",route=>{
      const cursor=Number(new URL(route.request().url()).searchParams.get("cursor") || 0);
      return route.fulfill({json:{items:rows.slice(cursor,cursor+50).map(row=>({...row,revision})),next_cursor:cursor+50<size ? String(cursor+50) : null,as_of:new Date().toISOString(),timezone:"Asia/Saigon"}});
    });
    await page.route("**/events/counts*",route=>route.fulfill({json:{as_of:new Date().toISOString(),timezone:"Asia/Saigon",today_start:"2026-11-25T17:00:00Z",today_end:"2026-11-26T17:00:00Z",
      pending:{group_count:size,event_count:size},high:{group_count:size,event_count:size},today:{group_count:0,event_count:0},closed:{group_count:0,event_count:0},ongoing:{group_count:0,event_count:0},top_ongoing_group_id:null}}));
    await page.route(/\/api\/v1\/events\/groups\/[^/?]+$/,route=>{const id=new URL(route.request().url()).pathname.split("/").pop();return route.fulfill({json:{...base,group_id:id,requested_group_id:id}});});
    await page.route(/\/api\/v1\/events\/[0-9a-f-]{36}$/,route=>route.fulfill({json:{...base.representative_event,snapshot_path:null,clip_path:null,metadata:{}}}));
    await page.addInitScript(()=>{window.listLongTasks=[];new PerformanceObserver(list=>window.listLongTasks.push(...list.getEntries().map(entry=>entry.duration))).observe({type:"longtask",buffered:true});});
    await page.goto(manifest.url+"/events");
    const list=page.getByRole("list",{name:"Danh sách nhóm cảnh báo"});
    for(let loaded=50;loaded<=size;loaded+=50) {
      await expect(list.locator("[data-group-id]")).toHaveCount(loaded).catch(async error=>{
        await fs.writeFile(".runtime/task06-perf-debug.json",JSON.stringify({size,loaded,errors,requests,body:await page.locator("main").innerText()},null,2));throw error;
      });
      if(loaded<size) {
        await expect.poll(()=>page.evaluate(()=>{
          const more=[...document.querySelectorAll(".alert-panel-footer button")].find(button=>button.textContent === "Tải thêm");
          if(!more || more.disabled) return false;
          more.click();return true;
        })).toBe(true);
      }
    }
    const loaded=await page.evaluate(()=>({at:performance.now(),nodes:document.querySelectorAll("*").length,rows:document.querySelectorAll("[data-group-id]").length,unique:new Set([...document.querySelectorAll("[data-group-id]")].map(node=>node.dataset.groupId)).size}));
    await page.evaluate(()=>{window.refreshMark=performance.now();});revision=2;
    await page.getByRole("button",{name:"Làm mới",exact:true}).click();
    await page.waitForFunction(n=>document.querySelectorAll(".alert-row-flash").length === n,size);
    const refresh=await page.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve(performance.now()-window.refreshMark)))));
    const scroll=await list.evaluate(node=>new Promise(resolve=>{const start=performance.now();node.scrollTop=node.scrollHeight;requestAnimationFrame(()=>requestAnimationFrame(()=>resolve(performance.now()-start)));}));
    expect(errors).toEqual([]);expect(loaded.unique).toBe(size);
    const tasks=await page.evaluate(()=>window.listLongTasks);
    samples.push({size,loadAllMs:+loaded.at.toFixed(1),domNodes:loaded.nodes,uniqueRows:loaded.unique,refreshToPaintMs:+refresh.toFixed(1),scrollToPaintMs:+scroll.toFixed(1),longTasks:tasks.length,maxLongTaskMs:+Math.max(0,...tasks).toFixed(1)});
    console.log(JSON.stringify(samples.at(-1)));await page.close();
  }
  const out="../docs-ai/designs/alerts-review-20261125/task06";await fs.mkdir(out,{recursive:true});
  const report={stage,chrome:browser.version(),viewport:"1600x1080",synthetic_api:true,page_size:50,runs_per_size:1,includes_auth_restore_network_and_100ms_refresh_debounce:true,no_detector_or_video_benchmark:true,samples};
  await fs.writeFile(`${out}/list-${stage}.json`,JSON.stringify(report,null,2));
  await fs.writeFile(`${out}/list-${stage}.csv`,Object.keys(samples[0]).join(",")+"\n"+samples.map(row=>Object.values(row).join(",")).join("\n")+"\n");
  await fs.writeFile(`${out}/list-${stage}.html`,`<!doctype html><html lang="vi"><meta charset="utf-8"><title>Đo danh sách ${stage}</title><style>body{font:16px system-ui;max-width:900px;margin:40px auto;color:#1d2b47}rect{fill:#378add}text{font:14px system-ui}</style><h1>Danh sách cảnh báo — ${stage}</h1><p>Dữ liệu API tổng hợp, cursor 50 hàng; một lượt mỗi cỡ. Thời gian refresh gồm debounce và mạng test; không phải benchmark hệ thống video.</p><svg viewBox="0 0 900 220" role="img" aria-label="Thời gian refresh đến paint">${samples.map((row,i)=>`<text x="0" y="${35+i*60}">${row.size} hàng</text><rect x="100" y="${15+i*60}" width="${row.refreshToPaintMs/Math.max(...samples.map(s=>s.refreshToPaintMs))*600}" height="30"/><text x="720" y="${35+i*60}">${row.refreshToPaintMs} ms</text>`).join("")}</svg><pre>${JSON.stringify(report,null,2)}</pre></html>`);
} finally {await browser.close();}
