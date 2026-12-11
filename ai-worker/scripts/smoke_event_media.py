"""Generate explicitly synthetic evidence with the real EvidenceManager."""
import argparse
from copy import deepcopy
from dataclasses import replace
from datetime import UTC, datetime
import json
from pathlib import Path
import subprocess
import time
from uuid import uuid4

import cv2
import numpy as np

from app.config.events_config import load_events_config
from app.events.security_event_engine import EventTransition
from app.media.evidence_manager import EvidenceManager


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--output-root', type=Path, required=True)
    parser.add_argument('--config', type=Path, required=True)
    parser.add_argument('--fixture', type=Path, required=True)
    args = parser.parse_args()
    root = args.output_root.resolve()
    root.mkdir(parents=True, exist_ok=True)
    config = load_events_config(args.config).media
    config = replace(config, pre_event_seconds=0.2, post_event_seconds=0.2, relative_root=Path('events'))
    manager = EvidenceManager(root, config, source_fps=10)
    template = json.loads(args.fixture.read_text(encoding='utf-8'))
    template['event_id'] = str(uuid4())
    template['attributes']['synthetic_test_evidence'] = True
    base = time.time()
    emitted = {}
    for index in range(15):
        at = base + index / 10
        frame = np.zeros((96, 160, 3), dtype=np.uint8)
        cv2.rectangle(frame, (10 + index * 3, 20), (45 + index * 3, 70), (40, 180, 40), -1)
        manager.observe_frame(template['camera_id'], at, frame)
        if index not in (2, 12):
            continue
        data = deepcopy(template)
        start = datetime.fromtimestamp(base + 0.2, UTC).isoformat(timespec='milliseconds')
        stamp = datetime.fromtimestamp(at, UTC).isoformat(timespec='milliseconds')
        data['lifecycle'] = 'start' if index == 2 else 'end'
        data['timestamps'] = {'started_at': start, 'last_observed_at': stamp,
                              'ended_at': None if index == 2 else stamp}
        data['attributes']['source_timestamp'] = at
        x = 10 + index * 3
        data['object']['bbox'] = {'x1': x, 'y1': 20, 'x2': x + 35, 'y2': 70}
        data['object']['foot_point'] = {'x': x + 17.5, 'y': 70}
        data['media'] = {'snapshot_path': None, 'clip_path': None}
        enriched = manager.handle_transition(EventTransition(data)).payload
        emitted[data['lifecycle']] = enriched
    manager.flush()
    for lifecycle, payload in emitted.items():
        (root / f'event-{lifecycle}.json').write_text(json.dumps(payload, indent=2) + '\n', encoding='utf-8')
    clip = root / emitted['end']['media']['clip_path']
    if not clip.is_file():
        raise RuntimeError('Synthetic event clip was not finalized')
    details = None
    try:
        details = json.loads(subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries',
            'stream=codec_name,pix_fmt,width,height', '-of', 'json', str(clip)], text=True))
        assert details['streams'][0]['codec_name'] == 'h264'
    except FileNotFoundError:
        pass  # Native Windows uses Media Foundation; Chrome verifies its codec.
    report = {'synthetic': True, 'clip_path': emitted['end']['media']['clip_path'],
              'evidence': emitted['start']['attributes']['evidence'], 'ffprobe': details}
    (root / 'media-report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print(json.dumps(report))


if __name__ == '__main__':
    main()
