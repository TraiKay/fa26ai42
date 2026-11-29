import fs from "node:fs/promises";
import path from "node:path";
import {pathToFileURL} from "node:url";
import {chromium,expect} from "@playwright/test";

const root=path.resolve(import.meta.dirname,"../..");
const folder=(await fs.readFile(path.join(root,"ai-worker/.runtime/legacy-yolov8-current.txt"),"utf8")).replace(/^\uFEFF/,"").trim();
const report=JSON.parse(await fs.readFile(path.join(folder,"result.json"),"utf8"));
if(!report.passed)throw Error("Run the Docker smoke first");
const browser=await chromium.launch({channel:"chrome"});
try{
  const page=await browser.newPage(),results=[];
  for(const video of report.videos){
    await page.goto(pathToFileURL(path.join(folder,video.preview)).href);
    const player=page.locator("video");await expect(player).toBeVisible();
    const playback=await player.evaluate(async element=>{
      element.muted=true;await Promise.race([element.play(),new Promise((_,reject)=>setTimeout(()=>reject(Error("Playback timeout")),10000))]);element.pause();
      await new Promise((resolve,reject)=>{element.addEventListener("seeked",resolve,{once:true});setTimeout(()=>reject(Error("Seek timeout")),10000);element.currentTime=element.duration/2;});
      return {width:element.videoWidth,height:element.videoHeight,duration:element.duration,seekedTo:element.currentTime,error:element.error?.message ?? null};
    });
    expect(playback.width).toBeGreaterThan(0);expect(playback.error).toBeNull();results.push({file:video.preview,...playback});
  }
  await fs.writeFile(path.join(folder,"browser-playback.json"),JSON.stringify({browser:browser.version(),passed:true,videos:results,production_accessed:false},null,2));
  console.log("PASS legacy YOLOv8: both local H.264 clips play and seek in Chrome; no server accessed");
}finally{await browser.close();}
