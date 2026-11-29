"""What the program is made of and under which licences: the page "Licences"
of the editor. The exe carries it as a file, written when the exe was built
(``tools/build_exe.py``); run from the sources, the program puts the page
together anew from what is installed."""

from __future__ import annotations

import re
import sys
from importlib import metadata
from pathlib import Path

from game_remote import __version__
from game_remote.web import packaged, web_dir

NAME = "licences.txt"
# What the program asks for in ``pyproject.toml``; what these need in turn is
# found from them. Vosk is not here: only its libraries are taken (see
# ``listening``), and what its Python code needs stays out of the program.
PARTS = (
    "fastapi",
    "uvicorn",
    "websockets",
    "segno",
    "truststore",
    "pystray",
    "pillow",
    "sounddevice",
)
_LICENCE_RE = re.compile(r"licen[cs]e|copying|notice", re.IGNORECASE)
_RULE = "=" * 72

_VOSK = """https://alphacephei.com/vosk/

The program carries the libraries of Vosk, which recognise speech:
libvosk.dll, built by Alpha Cephei with Kaldi and OpenFst (Apache-2.0) and
OpenBLAS (BSD-3-Clause), and with it the libraries of the compiler it was
built with: libgcc_s_seh-1.dll and libstdc++-6.dll (GPL-3.0 with the GCC
Runtime Library Exception) and libwinpthread-1.dll (MIT and BSD-3-Clause,
of the mingw-w64 project). The Apache License 2.0 is given in full at the
end of this page, with the icons.

The model of speech is not a part of the program. It is downloaded from
https://alphacephei.com/vosk/models when the user asks for it, and comes
under the Apache License 2.0 as well."""

_PORTAUDIO = """http://www.portaudio.com/license.html

PortAudio by Ross Bencina and Phil Burk reads the microphone. Its library
comes with sounddevice and was built by the makers of sounddevice:
https://github.com/spatialaudio/portaudio-binaries. Of the libraries they
ship the program carries one: the one for this kind of processor that is
built without the ASIO SDK."""


def text() -> str:
    """The page: the one the exe was built with, or one put together now."""
    written = packaged(NAME)
    return written.read_text(encoding="utf-8") if written.is_file() else collect()


def collect() -> str:
    """Puts the page together from what is installed next to the program."""
    signs = web_dir("shared") / "signs"
    sections = [
        _section(
            f"Game Remote {__version__} — MIT",
            "https://github.com/godsfear/game-remote",
            # The sources have the file; an exe is given the page whole.
            _read(Path(__file__).resolve().parents[2] / "LICENSE"),
        ),
        "Game Remote is made with the programs below. Each of them comes under\n"
        "its own licence, which is given here as its makers ship it.",
        _section(
            f"Python {sys.version.split()[0]} — PSF-2.0",
            _read(Path(sys.base_prefix) / "LICENSE.txt")
            or "https://docs.python.org/3/license.html",
        ),
        *[
            _section(f"{part.metadata['Name']} {part.version} — {_licence(part)}", *_texts(part))
            for part in _parts()
        ],
    ]
    if sys.platform == "win32":  # the voice is heard on Windows only
        sections += [
            _section(f"Vosk {_version('vosk')} — Apache-2.0", _VOSK),
            _section("PortAudio — MIT", _PORTAUDIO),
        ]
    sections.append(
        _section(
            "Material Design Icons — Apache-2.0",
            *[_read(signs / name) for name in ("NOTICE", "LICENSE", "LICENSE-APACHE-2.0")],
        )
    )
    return "\n\n\n".join(sections) + "\n"


def _section(title: str, *bodies: str) -> str:
    return "\n\n".join([f"{_RULE}\n{title}\n{_RULE}", *[body for body in bodies if body]])


def _read(path: Path) -> str:
    return path.read_text(encoding="utf-8", errors="replace").strip() if path.is_file() else ""


def _version(name: str) -> str:
    try:
        return metadata.version(name)
    except metadata.PackageNotFoundError:
        return ""


def _parts() -> list[metadata.Distribution]:
    """``PARTS`` and everything they need that is installed, by name. What
    is not installed is for another system, or for something of a part that
    the program does not use."""
    found: dict[str, metadata.Distribution] = {}
    wanted = list(PARTS)
    while wanted:
        name = wanted.pop()
        key = re.sub(r"[-_.]+", "-", name).lower()
        if key in found:
            continue
        try:
            part = metadata.distribution(name)
        except metadata.PackageNotFoundError:
            continue
        found[key] = part
        wanted += [
            re.split(r"[^A-Za-z0-9._-]", need, maxsplit=1)[0]
            for need in part.requires or []
            if "extra ==" not in need
        ]
    return [found[key] for key in sorted(found)]


def _licence(part: metadata.Distribution) -> str:
    """The name of the licence, as the part itself gives it."""
    kinds = [
        kind.rsplit("::", 1)[-1].strip()
        for kind in part.metadata.get_all("Classifier") or []
        if kind.startswith("License ::")
    ]
    return part.metadata.get("License-Expression") or ", ".join(kinds) or "see below"


def _texts(part: metadata.Distribution) -> list[str]:
    """The licence files the part was installed with."""
    files = [
        file
        for file in part.files or []
        if ".dist-info" in str(file) and _LICENCE_RE.search(file.name)
    ]
    return [_read(Path(str(part.locate_file(file)))) for file in files]
