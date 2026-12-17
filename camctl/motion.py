from __future__ import annotations

from dataclasses import dataclass
from typing import Optional, Tuple

import numpy as np

from .models import Frame


@dataclass
class MotionResult:
    detected: bool
    score: float                       # fraction of pixels changed
    bbox: Optional[Tuple[int, int, int, int]] = None  # x0, y0, x1, y1


class MotionDetector:
    """Frame-differencing motion detector with running-average background."""

    def __init__(self, threshold: int = 25, min_area: float = 0.002, alpha: float = 0.05):
        self.threshold, self.min_area, self.alpha = threshold, min_area, alpha
        self._bg: Optional[np.ndarray] = None

    def reset(self):
        self._bg = None

    def update(self, frame: Frame) -> MotionResult:
        gray = frame.image.astype(np.float32).mean(axis=2)
        if self._bg is None:
            self._bg = gray
            return MotionResult(False, 0.0)
        mask = np.abs(gray - self._bg) > self.threshold
        self._bg = (1 - self.alpha) * self._bg + self.alpha * gray
        score = float(mask.mean())
        if score < self.min_area:
            return MotionResult(False, score)
        ys, xs = np.nonzero(mask)
        return MotionResult(True, score, (int(xs.min()), int(ys.min()), int(xs.max()), int(ys.max())))
