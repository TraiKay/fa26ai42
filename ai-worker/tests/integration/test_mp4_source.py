from pathlib import Path

import pytest

from app.video.source import MP4VideoSource


REUSE_PROJECT_ROOT = Path(__file__).resolve().parents[3]
SAMPLE_VIDEO = (
    REUSE_PROJECT_ROOT
    / "media"
    / "samples"
    / "BEN DINH CAM 102_2026_01_21_8PM_22_20.mp4"
)


@pytest.mark.integration
def test_mp4_source_reads_real_sample_frames() -> None:
    assert SAMPLE_VIDEO.is_file(), "sample must be copied into reuse_project/media/samples"

    with MP4VideoSource(SAMPLE_VIDEO) as source:
        packets = [source.read() for _ in range(3)]

    assert all(packet is not None for packet in packets)
    assert [packet.frame_number for packet in packets if packet is not None] == [1, 2, 3]
    assert all(packet.frame.size > 0 for packet in packets if packet is not None)
    assert all(packet.source_time_seconds >= 0 for packet in packets if packet is not None)
