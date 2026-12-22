"""Where opentrack waits for the head pose: the UDP ports of its process, as Windows tells them.

The port of the input "UDP over network" is a setting of opentrack, 4242 unless
the user chose another. Its files of settings lie in a folder whose name goes
with its version, so the lab does not read them: it asks Windows which ports
the running opentrack.exe listens on. opentrack opens the port only while it
tracks, after "Start".
"""

from __future__ import annotations

import ctypes
import logging
import socket
import struct
import sys
from ctypes import wintypes
from dataclasses import dataclass

log = logging.getLogger(__name__)

PROGRAM = "opentrack.exe"
_SNAPSHOT_OF_PROCESSES = 0x2  # TH32CS_SNAPPROCESS
_ROWS_WITH_THE_OWNER = 1  # UDP_TABLE_OWNER_PID
_TOO_SMALL = 122  # ERROR_INSUFFICIENT_BUFFER
# MIB_UDPROW_OWNER_PID and MIB_UDP6ROW_OWNER_PID: the size of a row and where
# its port stands; the process id follows the port.
_TABLES = ((socket.AF_INET, 12, 4), (socket.AF_INET6, 28, 20))


@dataclass(frozen=True)
class Found:
    running: bool
    ports: tuple[int, ...] = ()


class _Process(ctypes.Structure):
    _fields_ = (
        ("dwSize", wintypes.DWORD),
        ("cntUsage", wintypes.DWORD),
        ("th32ProcessID", wintypes.DWORD),
        ("th32DefaultHeapID", ctypes.c_size_t),
        ("th32ModuleID", wintypes.DWORD),
        ("cntThreads", wintypes.DWORD),
        ("th32ParentProcessID", wintypes.DWORD),
        ("pcPriClassBase", wintypes.LONG),
        ("dwFlags", wintypes.DWORD),
        ("szExeFile", wintypes.WCHAR * 260),
    )


def _processes(program: str) -> set[int]:
    """The ids of the running processes whose file has this name."""
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateToolhelp32Snapshot.restype = wintypes.HANDLE
    kernel.CreateToolhelp32Snapshot.argtypes = (wintypes.DWORD, wintypes.DWORD)
    for walk in (kernel.Process32FirstW, kernel.Process32NextW):
        walk.argtypes = (wintypes.HANDLE, ctypes.POINTER(_Process))
    kernel.CloseHandle.argtypes = (wintypes.HANDLE,)
    snapshot = kernel.CreateToolhelp32Snapshot(_SNAPSHOT_OF_PROCESSES, 0)
    if snapshot in (None, ctypes.c_void_p(-1).value):
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        entry = _Process()
        entry.dwSize = ctypes.sizeof(_Process)
        found = set()
        more = kernel.Process32FirstW(snapshot, ctypes.byref(entry))
        while more:
            if entry.szExeFile.lower() == program.lower():
                found.add(entry.th32ProcessID)
            more = kernel.Process32NextW(snapshot, ctypes.byref(entry))
        return found
    finally:
        kernel.CloseHandle(snapshot)


def _sockets(family: int, row: int, port_at: int) -> list[tuple[int, int]]:
    """(port, process id) of every UDP socket of this family that is open now."""
    ask = ctypes.WinDLL("iphlpapi").GetExtendedUdpTable
    ask.argtypes = (
        ctypes.c_void_p,
        ctypes.POINTER(wintypes.DWORD),
        wintypes.BOOL,
        wintypes.ULONG,
        ctypes.c_int,
        wintypes.ULONG,
    )
    size = wintypes.DWORD(0)
    ask(None, ctypes.byref(size), False, family, _ROWS_WITH_THE_OWNER, 0)
    for _ in range(4):  # the table may grow between the two calls
        table = ctypes.create_string_buffer(size.value)
        result = ask(table, ctypes.byref(size), False, family, _ROWS_WITH_THE_OWNER, 0)
        if result == 0:
            break
        if result != _TOO_SMALL:
            raise OSError(result, "GetExtendedUdpTable")
    else:
        raise OSError(_TOO_SMALL, "GetExtendedUdpTable")
    (count,) = struct.unpack_from("<I", table, 0)
    found = []
    for i in range(count):
        port, process = struct.unpack_from("<II", table, 4 + i * row + port_at)
        found.append((socket.ntohs(port & 0xFFFF), process))
    return found


def look(program: str = PROGRAM) -> Found | None:
    """Whether the program runs and which UDP ports it listens on. None: this PC
    cannot tell (not Windows, or Windows refused): the caller keeps its default."""
    if sys.platform != "win32":
        return None
    try:
        processes = _processes(program)
        if not processes:
            return Found(False)
        ports = {
            port for table in _TABLES for port, process in _sockets(*table) if process in processes
        }
        return Found(True, tuple(sorted(ports)))
    except OSError:
        log.exception("Could not look for %s", program)
        return None
