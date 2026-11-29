"""Offline full runtime sessions: actual video/model/tracker/ROI/evidence, in-memory Redis sink."""
from __future__ import annotations
import argparse
from collections import Counter
from datetime import datetime,UTC
import hashlib
import json
import os
from pathlib import Path
import subprocess
from threading import Event
from uuid import uuid4


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output",type=Path,required=True)
    parser.add_argument("--sha256",required=True)
    parser.add_argument("--max-frames",type=int,required=True)
    parser.add_argument("--videos",nargs="+",required=True)
    args=parser.parse_args()
    if args.max_frames<1:raise ValueError("Positive frame limit required")
    if (args.output/"result.json").exists():raise FileExistsError("Use a fresh output directory")
    import torch
    import ultralytics
    from app import runtime
    from app.detection.model_loader import load_yolo_model
    root=Path("/workspace")
    weights=root/"models/yolov10n.pt"
    checksum=hashlib.sha256(weights.read_bytes()).hexdigest()
    if checksum!=args.sha256:raise ValueError("Candidate weights changed")
    expected={c["id"]:c["name"] for c in json.loads((root/"config/ai.yaml").read_text())["classes"]}
    loaded=load_yolo_model(weights)
    if loaded.names!=expected:raise ValueError("Class mapping differs")
    original_source=runtime.MP4VideoSource
    report={"recorded_at":datetime.now(UTC).isoformat(),"sha256":checksum,"class_names":loaded.names,
            "torch":torch.__version__,"ultralytics":ultralytics.__version__,"cuda":torch.cuda.is_available(),
            "GPU":torch.cuda.get_device_name(0) if torch.cuda.is_available() else None,
            "production_accessed":False,"network":"none","ROI":"synthetic full-frame test only",
            "accuracy_or_benchmark_claim":False,"videos":[]}
    totals=Counter()
    for index,uri in enumerate(args.videos,1):
        camera_id,roi_id=str(uuid4()),str(uuid4())
        camera={"public_id":camera_id,"source_type":"file","source_uri":uri,"secret_ref":None,
                "rois":[{"public_id":roi_id,"name":"Offline full-frame ROI","rule_type":"intrusion","enabled":True,
                          "polygon":[[0,0],[1,0],[1,1],[0,1]],"coordinate_space":{"mode":"normalized","width":1,"height":1},
                          "groups_watched":["people","two_wheelers","four_wheelers"],"groups_forbidden":[],"rule_parameters":{}}]}
        source_state={"frames":0}
        def limited_source(path):
            source=original_source(path)
            class LimitedSource:
                fps=source.fps
                def read(self):
                    if source_state["frames"]>=args.max_frames:return None
                    packet=source.read()
                    if packet is not None:source_state["frames"]+=1
                    return packet
                def close(self):source.close()
            return LimitedSource()
        runtime.MP4VideoSource=limited_source
        events=[];live=[]
        class Sink:
            def set(self,key,value):
                metadata=json.loads(value)
                if metadata["camera_id"]!=camera_id:raise ValueError("Cross-camera metadata")
                for obj in metadata["objects"]:
                    if not obj["canonical_track_id"].startswith(metadata["camera_session_id"]+":"):raise ValueError("Track/session mismatch")
                    totals[obj["class_name"]]+=1
                live.append(metadata)
            def xadd(self,stream,fields):events.append(json.loads(fields["payload"]))
        try:
            if runtime.run_camera(Sink(),camera,[],Event(),root)!="eof":raise RuntimeError("Expected finite video EOF")
        finally:runtime.MP4VideoSource=original_source
        if not live or source_state["frames"]==0:raise RuntimeError("No live frames from real runtime pipeline")
        clips=[]
        for payload in events:
            media=payload["media"]
            if media.get("snapshot_path") and not (root/"media"/media["snapshot_path"]).is_file():raise RuntimeError("Snapshot missing")
            if payload["lifecycle"]=="end" and media.get("clip_path"):
                path=root/"media"/media["clip_path"]
                if not path.is_file():raise RuntimeError("Finalized evidence clip missing")
                probe=json.loads(subprocess.check_output(["ffprobe","-v","error","-select_streams","v:0","-show_entries","stream=codec_name,width,height","-of","json",str(path)],text=True))["streams"][0]
                if probe["codec_name"]!="h264":raise RuntimeError("Expected browser-compatible H.264")
                clips.append({"path":"media/"+media["clip_path"],"codec":probe})
        target=args.output/f"video-{index:02d}";target.mkdir()
        (target/"live-frame.json").write_text(json.dumps(live[-1],indent=2),encoding="utf-8")
        (target/"events.json").write_text(json.dumps(events,indent=2),encoding="utf-8")
        item={"source":uri,"source_sha256":hashlib.sha256((root/"media"/uri).read_bytes()).hexdigest(),
              "decoded_frames":source_state["frames"],"published_frames":len(live),
              "object_occurrences":sum(len(frame["objects"]) for frame in live),
              "canonical_tracks":len({o["canonical_track_id"] for frame in live for o in frame["objects"]}),
              "event_messages":len(events),"clips":clips,"last_sequence":live[-1]["frame_sequence"]}
        report["videos"].append(item)
        print("PASS video",index,"decoded",source_state["frames"],"objects",item["object_occurrences"],"events",len(events),"clips",len(clips),flush=True)
    report["class_occurrences"]=dict(totals)
    if not totals or not any(item["clips"] for item in report["videos"]):raise RuntimeError("Expected some real detections and offline evidence")
    report["passed"]=True
    (args.output/"result.json").write_text(json.dumps(report,ensure_ascii=False,indent=2)+"\n",encoding="utf-8")


if __name__=="__main__":main()
