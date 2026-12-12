"""Write zero-filled regions as holes in a new extraction file."""

import os
import sys
from typing import IO

_ZERO_BLOCK = bytes(4096)


def _enable_sparse(fd: int) -> bool:
    if sys.platform != "win32":
        return True

    import ctypes
    import msvcrt
    from ctypes import wintypes

    # FSCTL_SET_SPARSE must succeed before seeking over zeros on Windows.
    # If the volume refuses the request, keep writing the original bytes.
    returned = wintypes.DWORD()
    return bool(
        ctypes.windll.kernel32.DeviceIoControl(
            wintypes.HANDLE(msvcrt.get_osfhandle(fd)),
            0x000900C4,
            None,
            0,
            None,
            0,
            ctypes.byref(returned),
            None,
        )
    )


class SparseWriter:
    """Preserve logical offsets without assuming a source runlist is complete."""

    def __init__(self, output: IO[bytes]):
        self.output = output
        self._enabled: bool | None = None

    def write(self, data: bytes) -> None:
        start = 0
        while self._enabled is not False:
            hole = data.find(_ZERO_BLOCK, start)
            if hole < 0:
                break
            if self._enabled is None:
                self._enabled = _enable_sparse(self.output.fileno())
                if not self._enabled:
                    break

            if hole > start:
                self.output.write(data[start:hole])
            end = hole + len(_ZERO_BLOCK)
            while data.startswith(_ZERO_BLOCK, end):
                end += len(_ZERO_BLOCK)
            self.output.seek(end - hole, os.SEEK_CUR)
            start = end
        if start < len(data):
            self.output.write(data[start:])

    def finish(self, size: int) -> None:
        if self._enabled:
            # Seeking past EOF alone does not extend a trailing hole.
            self.output.truncate(size)
