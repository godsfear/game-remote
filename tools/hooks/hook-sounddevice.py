"""Tells PyInstaller what of sounddevice goes into the exe: the one PortAudio
library the program loads. The hook PyInstaller has of its own takes all that
sounddevice ships: libraries for other processors, and those built with the
ASIO SDK of Steinberg, which the program never loads (see ``listening``) and
which come under terms of their own.

The name is chosen the way ``sounddevice`` itself chooses it."""

import pathlib
import platform
import sysconfig

from PyInstaller.utils.hooks import get_module_file_attribute

_module = pathlib.Path(get_module_file_attribute("sounddevice")).parent
_folder = _module / "_sounddevice_data" / "portaudio-binaries"
_kind = "arm64" if "arm64" in sysconfig.get_platform() else platform.architecture()[0]
_library = _folder / f"libportaudio{_kind}.dll"

# Elsewhere than on Windows sounddevice is not a part of the program.
binaries = [(str(_library), str(_folder.relative_to(_module)))] if _library.is_file() else []
