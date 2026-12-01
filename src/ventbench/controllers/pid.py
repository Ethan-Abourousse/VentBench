"""ctypes binding for the C++ PID controller."""

import ctypes
import sys
from pathlib import Path


def default_library() -> Path:
    """Return the default CMake output path for the native library."""
    suffix = ".dylib" if sys.platform == "darwin" else ".so"
    return Path(__file__).resolve().parents[3] / "build" / "cpp" / f"libventbench_pid{suffix}"


class PID:
    """Own a native PID instance; close it when no longer needed."""

    def __init__(
        self, kp: float, ki: float, kd: float, bias: float,
        minimum: float, maximum: float, library: Path | None = None,
    ) -> None:
        path = library if library is not None else default_library()
        try:
            self._lib = ctypes.CDLL(str(path))
        except OSError as exc:
            raise RuntimeError(f"Cannot load PID library at {path}; build the C++ controller first") from exc
        self._lib.vb_pid_create.argtypes = [ctypes.c_double] * 6
        self._lib.vb_pid_create.restype = ctypes.c_void_p
        self._lib.vb_pid_destroy.argtypes = [ctypes.c_void_p]
        self._lib.vb_pid_destroy.restype = None
        self._lib.vb_pid_step.argtypes = [
            ctypes.c_void_p, ctypes.c_double, ctypes.c_double, ctypes.c_double,
            ctypes.POINTER(ctypes.c_double),
        ]
        self._lib.vb_pid_step.restype = ctypes.c_int
        self._lib.vb_pid_reset.argtypes = [ctypes.c_void_p]
        self._lib.vb_pid_reset.restype = ctypes.c_int
        self._handle = self._lib.vb_pid_create(kp, ki, kd, bias, minimum, maximum)
        if not self._handle:
            raise ValueError("Invalid PID parameters or native allocation failed")

    def step(self, setpoint: float, measurement: float, dt: float) -> float:
        """Return the saturated actuator command."""
        if not self._handle:
            raise RuntimeError("PID controller is closed")
        output = ctypes.c_double()
        if self._lib.vb_pid_step(self._handle, setpoint, measurement, dt, ctypes.byref(output)):
            raise ValueError("Invalid PID input or arithmetic overflow")
        return output.value

    def reset(self) -> None:
        """Clear integral and derivative history."""
        if not self._handle or self._lib.vb_pid_reset(self._handle):
            raise RuntimeError("PID controller is closed")

    def close(self) -> None:
        """Release the native controller."""
        if self._handle:
            self._lib.vb_pid_destroy(self._handle)
            self._handle = None

    def __enter__(self) -> "PID":
        return self

    def __exit__(self, *args: object) -> None:
        self.close()
