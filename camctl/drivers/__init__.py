from .base import CameraDriver, CameraError
from .simulated import SimulatedCamera

__all__ = ["CameraDriver", "CameraError", "SimulatedCamera", "create_driver"]


def create_driver(kind: str, camera_id: str, **kwargs) -> CameraDriver:
    """Factory: kind in {'simulated', 'opencv', 'onvif'}."""
    kind = kind.lower()
    if kind in ("sim", "simulated"):
        return SimulatedCamera(camera_id, **kwargs)
    if kind in ("opencv", "usb", "rtsp"):
        from .opencv_driver import OpenCVCamera
        return OpenCVCamera(camera_id, **kwargs)
    if kind == "onvif":
        from .onvif_driver import ONVIFCameraDriver
        return ONVIFCameraDriver(camera_id, **kwargs)
    raise CameraError(f"unknown driver '{kind}'")
