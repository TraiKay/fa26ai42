"""H.264/MP4 writer for browser evidence; Windows Media Foundation or FFmpeg."""
from __future__ import annotations

import os
from pathlib import Path
import subprocess

import numpy as np

from app.media.video_writer import VideoWriter

WINDOWS_NATIVE_H264 = os.name == "nt"


class BrowserClipWriter:
    def __init__(self, root: Path, relative_path: str, size: tuple[int, int], fps: float) -> None:
        self.root = root.resolve()
        self.target = (self.root / relative_path).resolve()
        if not self.target.is_relative_to(self.root) or self.target == self.root:
            raise ValueError("Clip must remain below media root")
        if self.target.exists():
            raise FileExistsError("Completed event clip is immutable")
        self.target.parent.mkdir(parents=True, exist_ok=True)
        self.pending = self.target.with_name(self.target.stem + ".part.mp4")
        self.size = size
        width, height = size
        if min(size) < 1 or fps <= 0:
            raise ValueError("Invalid clip dimensions or fps")
        self.encoded_size = (width + width % 2, height + height % 2)
        self.native = None
        self.process = None
        if WINDOWS_NATIVE_H264:
            self.native = VideoWriter(self.root, codec="avc1")
            self.native.start(self.pending.relative_to(self.root), self.encoded_size, fps)
        else:
            self.process = subprocess.Popen([
                "ffmpeg", "-nostdin", "-v", "error", "-n", "-f", "rawvideo", "-pix_fmt", "bgr24",
                "-s", f"{self.encoded_size[0]}x{self.encoded_size[1]}", "-r", str(fps),
                "-i", "pipe:0", "-an", "-c:v", "libx264", "-preset", "veryfast", "-threads", "1",
                "-pix_fmt", "yuv420p", "-movflags", "+faststart", "-f", "mp4", str(self.pending),
            ], stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def write(self, frame: np.ndarray) -> None:
        width, height = self.size
        if frame.shape != (height, width, 3) or frame.dtype != np.uint8:
            raise ValueError("Clip frames must keep the source size and uint8 BGR format")
        if self.encoded_size != self.size:
            frame = np.pad(frame, ((0, height % 2), (0, width % 2), (0, 0)), mode="constant")
        if self.native is not None:
            self.native.write_frame(frame)
        else:
            self.process.stdin.write(frame.tobytes())

    def close(self, *, publish: bool = True) -> None:
        if self.native is not None:
            self.native.stop()
        else:
            try:
                self.process.stdin.close()
            except BrokenPipeError:
                pass
            try:
                result = self.process.wait(timeout=60)
            except subprocess.TimeoutExpired:
                self.process.kill()
                self.process.wait()
                raise OSError("Event clip encoder did not finish") from None
            if result != 0:
                raise OSError("Event clip encoder failed")
        if publish:
            if self.target.exists() or not self.pending.is_file() or self.pending.stat().st_size == 0:
                raise OSError("Event clip cannot be published")
            self.pending.replace(self.target)
