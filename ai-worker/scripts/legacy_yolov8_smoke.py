"""Offline inference preview for owner-provided legacy weights; no Redis/DB or runtime edits."""
from __future__ import annotations
import argparse
from collections import Counter
from datetime import UTC,datetime
import hashlib
import json
import math
from pathlib import Path
import subprocess
import sys
import time


def raw_to_canonical(model_names:dict[int,str],canonical_names:dict[int,str])->dict[int,int]:
    mapping={}
    for canonical_id,name in canonical_names.items():
        matches=[raw_id for raw_id,label in model_names.items() if label==name]
        if not matches:raise ValueError(f"Missing required class: {name}")
        if len(matches)!=1:raise ValueError(f"Ambiguous model class: {name}")
        mapping[matches[0]]=canonical_id
    return mapping


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model",type=Path,required=True)
    parser.add_argument("--config",type=Path,required=True)
    parser.add_argument("--videos",type=Path,nargs="+",required=True)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--sha256",required=True)
    parser.add_argument("--max-frames",type=int,default=120)
    args=parser.parse_args()
    if args.max_frames<1:raise ValueError("Frame limit must be positive")
    checksum=hashlib.sha256(args.model.read_bytes()).hexdigest()
    if checksum!=args.sha256.lower():raise ValueError("Copied model checksum differs")
    args.output.mkdir(parents=True,exist_ok=True)
    if (args.output/"result.json").exists():raise FileExistsError("Use a fresh output directory")
    import cv2
    import numpy as np
    import torch
    import ultralytics
    from ultralytics import YOLO
    from app.config.ai_config import load_ai_config,resolve_device

    config=load_ai_config(args.config)
    device=resolve_device(config.detector.device,torch.cuda.is_available())
    model=YOLO(str(args.model))
    if model.task!="detect":raise ValueError("Expected an object detector")
    names={int(index):name for index,name in model.names.items()}
    mapping=raw_to_canonical(names,config.class_names)
    report={"recorded_at":datetime.now(UTC).isoformat(),"model_sha256":checksum,"model_size_bytes":args.model.stat().st_size,
            "task":model.task,"names":names,"parameters":sum(p.numel() for p in model.model.parameters()),
            "raw_to_canonical":mapping,"canonical_names":config.class_names,
            "additional_classes":{key:value for key,value in names.items() if key not in mapping},
            "python":sys.version.split()[0],"ultralytics":ultralytics.__version__,"torch":torch.__version__,
            "cuda_available":torch.cuda.is_available(),"device":device,"GPU":torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
            "confidence_threshold":config.detector.confidence_threshold,"iou_threshold":config.detector.iou_threshold,
            "preview_labels":"Native nineteen-class detector output; no remapping/tracking/event integration applied",
            "live_compatible_without_remapping":mapping=={index:index for index in config.class_names},
            "runtime_config_changed":False,"DB_or_Redis_access":False,"accuracy_or_benchmark_claim":False,"videos":[]}
    for index,video in enumerate(args.videos,1):
        target=args.output/f"video-{index:02d}";target.mkdir(exist_ok=False)
        capture=cv2.VideoCapture(str(video))
        if not capture.isOpened():raise RuntimeError("Could not open sample video")
        fps=float(capture.get(cv2.CAP_PROP_FPS))
        if not math.isfinite(fps) or fps<=0:raise ValueError("Invalid source FPS")
        counts=Counter();supported=Counter();frames=0;samples=[];encoder=None;started=time.perf_counter()
        try:
            while frames<args.max_frames:
                ok,frame=capture.read()
                if not ok:break
                results=model.predict(frame,conf=config.detector.confidence_threshold,iou=config.detector.iou_threshold,
                                      device=device,verbose=False,save=False)
                result=results[0]
                if result.boxes is not None:
                    boxes=result.boxes.xyxy.cpu().numpy();scores=result.boxes.conf.cpu().numpy();ids=result.boxes.cls.cpu().numpy().astype(int)
                    if not np.isfinite(boxes).all() or not np.isfinite(scores).all():raise ValueError("Nonfinite model output")
                    for raw_id in ids:
                        counts[names[int(raw_id)]]+=1
                        if int(raw_id) in mapping:supported[config.class_names[mapping[int(raw_id)]]]+=1
                    if len(samples)<10 and len(ids):samples.append({"frame":frames,"objects":[{"native_class_id":int(raw),"name":names[int(raw)],"confidence":float(score),"bbox":[float(v) for v in box]} for raw,score,box in zip(ids,scores,boxes)]})
                annotated=result.plot()
                if encoder is None:
                    height,width=annotated.shape[:2]
                    with (target/"encoder.log").open("wb") as log:
                        encoder=subprocess.Popen(["ffmpeg","-hide_banner","-loglevel","error","-nostdin","-f","rawvideo","-pix_fmt","bgr24","-s",f"{width}x{height}","-r",str(fps),"-i","pipe:0","-an","-vf","pad=ceil(iw/2)*2:ceil(ih/2)*2","-c:v","libx264","-preset","veryfast","-pix_fmt","yuv420p","-movflags","+faststart",str(target/"preview.mp4")],stdin=subprocess.PIPE,stderr=log)
                    image_ok,jpeg=cv2.imencode(".jpg",annotated)
                    if not image_ok:raise RuntimeError("Preview JPEG encoding failed")
                    (target/"first-frame.jpg").write_bytes(jpeg.tobytes())
                encoder.stdin.write(annotated.tobytes());frames+=1
        finally:
            capture.release()
            if encoder is not None:
                encoder.stdin.close()
                if encoder.wait(timeout=60)!=0:raise RuntimeError("H.264 preview encoding failed; see encoder.log")
        if frames==0:raise RuntimeError("No sample frames decoded")
        playback=cv2.VideoCapture(str(target/"preview.mp4"));decoded=0
        while True:
            ok,_=playback.read()
            if not ok:break
            decoded+=1
        playback.release()
        if decoded!=frames:raise RuntimeError("Encoded preview frame count differs")
        probe=subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0","-show_entries","stream=codec_name,width,height,nb_frames","-of","json",str(target/"preview.mp4")],text=True)
        codec=json.loads(probe)["streams"][0]
        if codec["codec_name"]!="h264":raise RuntimeError("Expected browser-compatible H.264")
        video_report={"source":str(video),"source_sha256":hashlib.sha256(video.read_bytes()).hexdigest(),"frames":frames,"decoded_preview_frames":decoded,
                      "source_fps":fps,"detections_by_native_name":dict(counts),"five_supported_class_detections":dict(supported),
                      "native_person_moto_detections":counts["person_moto"],"first_nonempty_samples":samples,
                      "preview":f"video-{index:02d}/preview.mp4","codec":codec,"elapsed_seconds_including_render_encoding":time.perf_counter()-started}
        report["videos"].append(video_report)
        (target/"result.json").write_text(json.dumps(video_report,indent=2)+"\n",encoding="utf-8")
        print("PASS video",index,"frames",frames,"detections",sum(counts.values()),"native person_moto",counts["person_moto"],flush=True)
    report["passed"]=True
    (args.output/"result.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")
    print("PASS legacy YOLOv8 Docker inference; no production runtime or data changes",flush=True)


if __name__=="__main__":main()
