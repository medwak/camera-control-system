from __future__ import annotations

import time
from pathlib import Path
from typing import Optional

from .drivers.base import CameraDriver, CameraError
from .imageio import write_png

try:
    import cv2
except ImportError:  # pragma: no cover
    cv2 = None


def timestamp_name(prefix: str, ext: str) -> str:
    return f"{prefix}_{time.strftime('%Y%m%d_%H%M%S')}_{int(time.time() * 1000) % 1000:03d}.{ext}"


def snapshot(driver: CameraDriver, out_dir: str = "captures") -> Path:
    frame = driver.grab()
    return write_png(Path(out_dir) / timestamp_name(driver.camera_id, "png"), frame.image)


class Recorder:
    """Records video to MP4 (needs OpenCV) or falls back to a PNG sequence."""

    def __init__(self, driver: CameraDriver, out_dir: str = "recordings"):
        self.driver = driver
        self.out_dir = Path(out_dir)
        self._writer = None
        self._seq_dir: Optional[Path] = None
        self._count = 0
        self.path: Optional[Path] = None

    def start(self):
        self.out_dir.mkdir(parents=True, exist_ok=True)
        w, h = self.driver.resolution()
        fps = self.driver.fps() or 15.0
        if cv2 is not None:
            self.path = self.out_dir / timestamp_name(self.driver.camera_id, "mp4")
            self._writer = cv2.VideoWriter(str(self.path), cv2.VideoWriter_fourcc(*"mp4v"), fps, (w, h))
            if not self._writer.isOpened():
                self._writer = None
        if self._writer is None:
            self.path = self.out_dir / timestamp_name(self.driver.camera_id, "frames").replace(".frames", "")
            self.path.mkdir(parents=True, exist_ok=True)
            self._seq_dir = self.path
        self._count = 0

    def write(self, frame=None):
        frame = frame or self.driver.grab()
        if self._writer is not None:
            self._writer.write(cv2.cvtColor(frame.image, cv2.COLOR_RGB2BGR))
        elif self._seq_dir is not None:
            write_png(self._seq_dir / f"{self._count:06d}.png", frame.image)
        else:
            raise CameraError("recorder not started")
        self._count += 1

    def record(self, seconds: float):
        """Record for N seconds of camera time (frame-count based, works with the simulator)."""
        self.start()
        try:
            for _ in range(int(seconds * (self.driver.fps() or 15.0))):
                self.write()
        finally:
            self.stop()
        return self.path

    def stop(self):
        if self._writer is not None:
            self._writer.release()
            self._writer = None
        self._seq_dir = None

    @property
    def frames_written(self) -> int:
        return self._count
