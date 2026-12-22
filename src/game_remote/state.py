"""Everything the two servers share."""

from __future__ import annotations

import asyncio
import logging
import os
import sqlite3
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from game_remote import catalogue
from game_remote.access import PairingCodes, remove_legacy_key
from game_remote.autostart import Autostart, MemoryValue, windows_autostart
from game_remote.config import Settings
from game_remote.devices import DeviceStore
from game_remote.hub import RemoteHub
from game_remote.input import InputBackend, InputController, RecordingBackend
from game_remote.input.backend import default_backend
from game_remote.input.controller import DEFAULT_TAP_MS
from game_remote.input.windows import ForegroundInfo, OpenWindow, foreground_info, open_windows
from game_remote.listening import PRESSED_AS, Model, Voice, fetch_model, key_down
from game_remote.panels import SAMPLE_ID, PanelStore
from game_remote.saying import Speaker
from game_remote.updates import latest_version
from game_remote.user_settings import UserSettings, load_user_settings, save_user_settings

log = logging.getLogger(__name__)


@dataclass
class AppState:
    settings: Settings
    backend: InputBackend
    controller: InputController
    store: PanelStore
    hub: RemoteHub
    devices: DeviceStore
    pairing: PairingCodes
    user: UserSettings
    # Programs with an open window, for binding a panel to a game.
    windows: Callable[[], list[OpenWindow]] = open_windows
    # Asks for the version of the latest release; None when it is not known.
    latest_version: Callable[[], str | None] = latest_version
    # Gives a file of the catalogue of sets, when the user asks for it.
    download: catalogue.Download = catalogue.download
    # A newer version of the program that is out, for the editor to tell about.
    update: str | None = None
    # Whether Windows starts the program at sign-in. Real only in the exe.
    autostart: Autostart = field(default_factory=lambda: Autostart(MemoryValue(), None))
    # Set to ask for the latest version now, not when its day has passed.
    check_now: asyncio.Event = field(default_factory=asyncio.Event)
    # Set by the running program: stops both servers. None while nothing is running.
    stop: Callable[[], None] | None = None
    # Hears the voice commands; made when the state is, see build_state.
    voice: Voice | None = None
    # The loop the servers run in, while they run: the voice works in threads
    # of its own and asks the hub through it.
    loop: asyncio.AbstractEventLoop | None = None

    @property
    def fake_input(self) -> bool:
        return isinstance(self.backend, RecordingBackend)

    def save_active_sets(self, choices: dict[str, str]) -> None:
        if choices == self.user.active_sets:
            return
        chosen = self.user.model_copy(update={"active_sets": choices})
        save_user_settings(self.settings.user_settings_path, chosen)
        self.user = chosen

    def remember_active_sets(self) -> None:
        # Files may already have changed outside the editor. Even when settings
        # cannot be written, the phones must stop using a removed set.
        try:
            self.save_active_sets(self.store.active_sets)
        except OSError:
            log.exception("Could not save the current sets")

    async def publish_panels(self) -> None:
        self.remember_active_sets()
        await self.hub.broadcast_panels()


def open_devices(path: Path) -> DeviceStore:
    """Opens the list of paired devices. A file that SQLite cannot read is put
    aside, so the program still starts; the phones then pair again."""
    try:
        return DeviceStore(path)
    except sqlite3.DatabaseError:
        broken = path.with_name(path.name + ".broken")
        log.exception("Could not read %s; it is kept as %s", path, broken.name)
        os.replace(path, broken)
        return DeviceStore(path)


async def _call(function, *given):
    return function(*given)


def _in_loop(state: AppState, work, otherwise, seconds: float = 3.0):
    """Runs ``work`` in the loop of the servers and waits for it: the voice
    hears in a thread of its own, and the hub belongs to the loop. While no
    server runs, the answer is ``otherwise``."""
    if state.loop is None:
        work.close()
        return otherwise
    return asyncio.run_coroutine_threadsafe(work, state.loop).result(seconds)


def _voice_hears(state: AppState, on: bool) -> None:
    """The voice began or ceased to hear commands: the hub tells the phones."""
    state.hub.hears = on  # right away: a phone that connects now is told the truth
    if state.loop is not None:
        asyncio.run_coroutine_threadsafe(state.hub.set_hears(on), state.loop)


def _no_model(model: Model, into: Path, progress: Callable[[int], None]) -> None:
    raise OSError("test mode asks nothing outside the PC")


def _sample_windows() -> list[OpenWindow]:
    """What the window list shows in test mode, where no real window is involved."""
    return [
        OpenWindow(exe_name="notepad.exe", title="Untitled - Notepad", elevated=False),
        OpenWindow(exe_name="X4.exe", title="X4", elevated=False),
    ]


def _foreground() -> ForegroundInfo | None:
    return foreground_info() if sys.platform == "win32" else None


def _local_catalogue(folder: Path) -> catalogue.Download:
    """The catalogue of sets in test mode: a folder of the data. Without the
    folder there is none, as when GitHub does not answer."""

    def download(name: str, limit: int) -> bytes:
        if not folder.is_dir():
            raise catalogue.NoCatalogue(f"there is no folder {folder.name} in the data")
        with (folder / name).open("rb") as file:
            return file.read(limit + 1)

    return download


def build_state(
    settings: Settings, fake_input: bool = False, tap_ms: int = DEFAULT_TAP_MS
) -> AppState:
    settings.ensure_dirs()
    backend = RecordingBackend() if fake_input else default_backend()
    controller = InputController(backend, tap_ms=tap_ms)
    store = PanelStore(settings.panels_dir, settings.trash_dir)
    user = load_user_settings(settings.user_settings_path)
    store.active_sets = user.active_sets
    if SAMPLE_ID not in user.samples:
        try:
            store.install_sample()
            user = user.model_copy(update={"samples": [*user.samples, SAMPLE_ID]})
            save_user_settings(settings.user_settings_path, user)
        except (OSError, ValueError):  # ValueError: the packaged set could not be read
            log.exception("Could not install the ready-made panel")
    store.load()
    if remove_legacy_key(settings.data_dir):
        log.info("Removed the shared key of the first prototype; phones pair again by QR code")
    devices = open_devices(settings.db_path)
    pairing = PairingCodes()
    # With fake input nothing reaches a window, so the focus checks do not apply.
    foreground = (lambda: None) if fake_input else _foreground
    hub = RemoteHub(controller, store, devices, pairing, foreground=foreground)
    hub.language = user.forced_language
    windows = _sample_windows if fake_input else open_windows
    state = AppState(settings, backend, controller, store, hub, devices, pairing, user, windows)
    state.remember_active_sets()
    state.voice = Voice(
        settings.data_dir / "voice",
        lambda: state.user,
        lambda: _in_loop(state, _call(hub.voice_commands), []),
        lambda target, phrase: _in_loop(
            state, hub.press_by_voice(*target.button, phrase, version=target.version), "input_error"
        ),
        # Test mode stays on the PC: the model is not fetched.
        fetch=_no_model if fake_input else fetch_model,
        # A key the program holds down itself, for a button, is not the user talking.
        key=lambda name: key_down(name) and not controller.is_down(PRESSED_AS.get(name)),
        reply=lambda button: _in_loop(state, _call(hub.voice_reply, *button), ""),
        # Test mode makes no sound.
        speaker=None
        if fake_input
        else Speaker(settings.data_dir / "voice", lambda: state.user.voice_speaker),
        talking=lambda: bool(hub.talkers),
        hears=lambda on: _voice_hears(state, on),
        heard=lambda why: _in_loop(state, hub.voice_heard(why), None),
        panel_commands=lambda panel: _in_loop(state, _call(hub.panel_commands, panel), []),
    )
    if fake_input:
        # Test mode stays on the PC: nothing is asked outside it, and the box
        # of the start with Windows changes nothing in Windows.
        state.latest_version = lambda: None
        state.download = _local_catalogue(settings.data_dir / "catalogue")
        state.autostart = Autostart(MemoryValue(), "GameRemote.exe --no-browser")
    else:
        state.autostart = windows_autostart()
        state.autostart.refresh()
    return state
