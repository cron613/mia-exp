"""Optional C acceleration for expensive event automation. No Ren'Py dependency."""
import ctypes
from functools import lru_cache
from pathlib import Path
import platform
import sys


_PROPERTIES = {"gain": 0, "pan": 1, "cutoff": 2, "distance": 3}
_DoublePointer = ctypes.POINTER(ctypes.c_double)
MAX_NATIVE_POINTS_PER_INSTANCE = 65536  # 1 MiB of packed double pairs


class _Curve(ctypes.Structure):
    _fields_ = [("points", _DoublePointer), ("count", ctypes.c_size_t),
                ("property", ctypes.c_uint32)]


class _Controls(ctypes.Structure):
    _fields_ = [("gain", ctypes.c_double), ("pan", ctypes.c_double),
                ("attack", ctypes.c_double), ("release", ctypes.c_double),
                ("duration", ctypes.c_double), ("count", ctypes.c_size_t),
                ("curves", _Curve * 4)]


@lru_cache(maxsize=1)
def _library():
    if ctypes.sizeof(ctypes.c_void_p) != 8 or platform.machine().lower() not in ("amd64", "x86_64"):
        return None
    if sys.platform == "win32":
        filename = "mia_controls_win_amd64.dll"
    elif sys.platform.startswith("linux"):
        filename = "mia_controls_linux_x86_64.so"
    else:
        return None
    try:
        library = ctypes.CDLL(str(Path(__file__).resolve().parent / "native" / filename))
        library.mia_controls_abi.argtypes = []
        library.mia_controls_abi.restype = ctypes.c_uint32
        if library.mia_controls_abi() != 1:
            return None
        library.mia_controls_evaluate.argtypes = [ctypes.POINTER(_Controls), _DoublePointer,
                                                  ctypes.c_double, _DoublePointer]
        library.mia_controls_evaluate.restype = None
        return library
    except (OSError, AttributeError):
        # The portable Python path also supports platforms without a C build.
        return None


class NativeControls:
    """An instance-local set of automation curves and reusable C buffers."""

    def __init__(self, clip, library):
        automation = clip.get("automation", {})
        if len(automation) > 4 or any(len(spec["points"]) < 2 for spec in automation.values()):
            raise ValueError("Invalid native automation dimensions")
        self.parameters = tuple(spec["parameter"] for spec in automation.values())
        self.point_count = sum(len(spec["points"]) for spec in automation.values())
        self._control = _Controls(clip.get("gain", .5), clip.get("pan", 0),
                                  clip.get("attack", .03), clip.get("release", .15),
                                  clip["duration"], len(automation))
        # Keep the arrays alive for as long as C holds pointers to their data.
        self._points = []
        for index, (prop, spec) in enumerate(automation.items()):
            points = spec["points"]
            array = (ctypes.c_double * (2 * len(points)))(*(value for pair in points for value in pair))
            self._points.append(array)
            self._control.curves[index] = _Curve(array, len(points), _PROPERTIES[prop])
        self.values = (ctypes.c_double * 4)()
        self._result = (ctypes.c_double * 3)()
        self._control_pointer = ctypes.byref(self._control)
        self._evaluate = library.mia_controls_evaluate

    def evaluate(self, age):
        self._evaluate(self._control_pointer, self.values, age, self._result)
        return self._result[0], self._result[1], self._result[2]


def _qualifies(clip):
    automation = clip.get("automation", {})
    return len(automation) >= 2 or any(len(a["points"]) > 16 for a in automation.values())


def prepare_library(events):
    """Load the DLL during bank loading, never on the first playback tick."""
    if not any(_qualifies(clip) for event in events.values() for clip in event["clips"]):
        return False
    return _library() is not None


def compile_controls(clip, point_budget=MAX_NATIVE_POINTS_PER_INSTANCE):
    if not _qualifies(clip):
        return None
    if sum(len(spec["points"]) for spec in clip["automation"].values()) > point_budget:
        return None
    library = _library()
    return NativeControls(clip, library) if library is not None else None
