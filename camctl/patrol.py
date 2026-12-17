from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import List, Optional

from .drivers.base import CameraDriver
from .presets import PresetStore


@dataclass
class PatrolStep:
    preset: str
    dwell_s: float = 5.0


class Patrol:
    """Cycles a PTZ camera through presets, dwelling at each. Runs in a background thread."""

    def __init__(self, driver: CameraDriver, presets: PresetStore, steps: List[PatrolStep],
                 loops: int = 0, on_arrive=None):
        self.driver, self.presets, self.steps = driver, presets, steps
        self.loops = loops          # 0 = forever
        self.on_arrive = on_arrive  # callback(step, loop_index)
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self.current: Optional[str] = None

    def run(self):
        loop = 0
        while not self._stop.is_set() and (self.loops == 0 or loop < self.loops):
            for step in self.steps:
                if self._stop.is_set():
                    break
                self.driver.move_to(self.presets.get(self.driver.camera_id, step.preset))
                self.current = step.preset
                if self.on_arrive:
                    self.on_arrive(step, loop)
                self._stop.wait(step.dwell_s)
            loop += 1
        self.current = None

    def start(self):
        self._thread = threading.Thread(target=self.run, daemon=True, name="patrol")
        self._thread.start()

    def stop(self):
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=5)

    @property
    def running(self) -> bool:
        return bool(self._thread and self._thread.is_alive())
