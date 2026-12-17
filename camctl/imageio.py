"""Dependency-free PNG writer (so snapshots work without OpenCV)."""
from __future__ import annotations

import struct
import zlib
from pathlib import Path

import numpy as np


def write_png(path, image: np.ndarray) -> Path:
    img = np.ascontiguousarray(image, dtype=np.uint8)
    h, w, c = img.shape
    if c != 3:
        raise ValueError("expected HxWx3 RGB image")
    raw = b"".join(b"\x00" + img[y].tobytes() for y in range(h))

    def chunk(tag: bytes, data: bytes) -> bytes:
        body = tag + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)

    png = (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(raw, 6)) + chunk(b"IEND", b""))
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(png)
    return path


def encode_png(image: np.ndarray) -> bytes:
    import tempfile, os
    fd, name = tempfile.mkstemp(suffix=".png")
    os.close(fd)
    try:
        write_png(name, image)
        return Path(name).read_bytes()
    finally:
        os.unlink(name)
