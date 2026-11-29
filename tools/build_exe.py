"""Builds the single-file program with PyInstaller.

    pip install -e ".[dev]"
    python tools/build_exe.py

The result is dist/GameRemote.exe on Windows. On other systems the same
command builds dist/GameRemote, which is only useful to check the build.
"""

from __future__ import annotations

import sys
from pathlib import Path

import PyInstaller.__main__

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / "build"


def write_icon() -> Path | None:
    """The exe icon is the tray icon, drawn by the same code."""
    try:
        from game_remote.tray import make_icon_image
    except ImportError:
        return None
    try:
        image = make_icon_image(256)
    except ImportError:  # Pillow is only installed on Windows
        return None
    WORK.mkdir(exist_ok=True)
    path = WORK / "GameRemote.ico"
    image.save(path, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (256, 256)])
    return path


def voice_engine() -> list[str]:
    """The engine of the voice goes in as files: its libraries and the one
    file that describes them (see ``listening``). The Python code of the
    package, and what that needs, stays out."""
    from game_remote.listening import engine_folder

    folder = engine_folder()
    libraries = [f"--add-binary={library}:vosk" for library in sorted(folder.glob("*.dll"))]
    return [*libraries, f"--add-data={folder / 'vosk_cffi.py'}:vosk"]


def licences() -> str:
    """The page "Licences" goes in as a file: the exe has the programs it is
    made of and not what they were installed with, their licences among it."""
    from game_remote.licences import NAME, collect

    WORK.mkdir(exist_ok=True)
    page = WORK / NAME
    page.write_text(collect(), encoding="utf-8")
    return f"--add-data={page}:game_remote"


def main() -> None:
    args = [
        str(ROOT / "tools" / "exe_entry.py"),
        "--name=GameRemote",
        "--onefile",
        "--noconsole",
        "--noconfirm",
        "--clean",
        f"--paths={ROOT / 'src'}",
        f"--distpath={ROOT / 'dist'}",
        f"--workpath={WORK}",
        f"--specpath={WORK}",
        f"--add-data={ROOT / 'src' / 'game_remote' / 'web'}:game_remote/web",
        f"--add-data={ROOT / 'src' / 'game_remote' / 'samples'}:game_remote/samples",
        licences(),
        # Uvicorn picks its event loop, HTTP and WebSocket code by name at run time.
        "--collect-submodules=uvicorn",
        "--collect-submodules=websockets",
    ]
    if sys.platform == "win32":
        args.append("--hidden-import=pystray._win32")
        args += voice_engine()
        # Of the PortAudio libraries the one the program loads: see the hook.
        args.append(f"--additional-hooks-dir={ROOT / 'tools' / 'hooks'}")
        icon = write_icon()
        if icon:
            args.append(f"--icon={icon}")
    PyInstaller.__main__.run(args)
    if sys.platform == "win32":
        one_portaudio(ROOT / "dist" / "GameRemote.exe")


def one_portaudio(exe: Path) -> None:
    """Fails the build when the exe has another PortAudio library than the
    one the program loads: the page "Licences" says it has that one alone."""
    from PyInstaller.archive.readers import CArchiveReader

    found = sorted(name for name in CArchiveReader(str(exe)).toc if "libportaudio" in name)
    if len(found) != 1 or "asio" in found[0]:
        raise SystemExit(f"the exe should have one PortAudio library, and has {found}")


if __name__ == "__main__":
    main()
