"""Generate an offline browser preview from the real presence rule using simulated tracks."""

from math import ceil
from pathlib import Path
import sys

WORKER = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORKER))

from app.config.behavior_config import camera_behavior_config, presence_settings
from app.events.long_presence import LongPresence
from app.tracking.track_state_manager import TrackSnapshot


def track(track_id, class_id, name, group, bbox):
    x1, _, x2, y2 = bbox
    return TrackSnapshot(track_id, bbox, 0.95, class_id, name, group, ((x1 + x2) / 2, y2),
                         {class_id: 1}, frozenset({track_id}))


def box(bbox, label, highlight=False):
    x1, y1, x2, y2 = bbox
    style = f"left:{x1 / 4}%;top:{y1 / 2.25}%;width:{(x2-x1) / 4}%;height:{(y2-y1) / 2.25}%"
    return f'<div class="box{" yellow" if highlight else ""}" style="{style}"><span>{label}</span></div>'


def main():
    config = camera_behavior_config(WORKER.parent / "config" / "behaviors.yaml", "preview", [])
    settings = presence_settings(config)
    if settings is None or not settings.enabled:
        raise ValueError("The preview requires an enabled presence rule")
    observer = LongPresence(settings)
    person = track(8, 3, "person", "people", (90, 64, 175, 190))
    moto = track(12, 0, "moto", "two_wheelers", (235, 127, 349, 190))
    first_highlight = ceil(settings.threshold_seconds * 4)
    states = {max(0, first_highlight - 4): "Trước ngưỡng", first_highlight: "Đủ ngưỡng",
              first_highlight + 16: "Tiếp tục đếm"}
    cards = []
    for index in range(first_highlight + 17):
        at = index / 4
        result = observer.observe(at, (person, moto))
        if index not in states:
            continue
        data = next(iter(result.visible), None)
        label = "Người · ID 8"
        if data:
            minutes, seconds = divmod(data.duration_ms // 1000, 60)
            hours, minutes = divmod(minutes, 60)
            label += f"<br>Hiện diện lâu · {hours:02}:{minutes:02}:{seconds:02}"
        cards.append(
            f'<article><h2>{states[index]}</h2><div class="frame">'
            f'{box(person.bbox, label, bool(data))}{box(moto.bbox, "Xe máy · ID 12")}</div></article>'
        )
    target = WORKER / ".runtime" / "long-presence-step2" / "index.html"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text('''<!doctype html>
<html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>Hiện diện lâu · Bản thử</title>
<style>
*{box-sizing:border-box}body{margin:0;padding:clamp(16px,4vw,48px);background:#eef2f8;color:#182640;font:16px system-ui}
h1{margin:0 0 .3em}h2{font-size:1rem;margin:0 0 .8em}p{margin:0 0 24px;color:#415371}
main{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,330px),1fr));gap:12px}
article{background:#fff;border:1px solid #cdd6e3;padding:12px;border-radius:8px}
.frame{position:relative;aspect-ratio:16/9;background:#233556;border-radius:4px}
.box{position:absolute;border:2px solid #9cbdee;color:#fff}.box.yellow{border-color:#ffd34f;color:#141d2c}
.box span{display:block;position:absolute;bottom:100%;left:-2px;background:#233556;padding:3px 6px;white-space:nowrap;font-size:12px}
.box.yellow span{background:#ffd34f}
</style><h1>Hiện diện lâu</h1>
<p>Dữ liệu mô phỏng. Khung và thời lượng lấy từ luật đang kiểm thử.</p><main>'''
        + "\n".join(cards) + "</main></html>", encoding="utf-8")
    print(target)


if __name__ == "__main__":
    main()
