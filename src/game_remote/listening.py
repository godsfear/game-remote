"""Hears voice commands: the engine, its model, the microphone, and the key
that is held while a command is said. ``Voice`` keeps the pieces together.
Which button a phrase means is decided in ``voice``; the button is pressed by
the hub, like a touch of a phone.

The engine is Vosk, chosen by trial (``PLAN.md``, "After 0.12"). Of its
package only the libraries are taken: its Python code would bring ``requests``
and more into the program, and is not needed to call a dozen functions. The
model is not a part of the program: it is fetched when the voice is turned on.
"""

from __future__ import annotations

import array
import collections
import contextlib
import functools
import hashlib
import importlib.util
import io
import itertools
import json
import logging
import os
import shutil
import ssl
import sys
import threading
import time
import urllib.parse
import urllib.request
import wave
import zipfile
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

from game_remote import __version__
from game_remote.saying import REFUSED, Speaker, sound_devices
from game_remote.voice import VoiceTarget, grammar, heard, nearest

log = logging.getLogger(__name__)

RATE = 16000
# What the microphone hands over at a time: 32 ms.
BLOCK = 512
# A command begins a little before the key is down and ends a little after it
# is up: so much is kept of the one, in blocks, and of the other, in seconds.
BEFORE = 8
AFTER = 0.15
# A key held for less than this was only touched; for more, it got stuck.
SHORTEST, LONGEST = 0.25, 15.0
# The keys to hold while speaking, by the names the settings keep, with the
# codes Windows knows them by. The key is asked about, never taken away: the
# game gets it too, so it should be one the game does not use.
KEYS = {
    "rctrl": 0xA3,
    "ralt": 0xA5,
    "rshift": 0xA1,
    "caps": 0x14,
    "scroll": 0x91,
    "pause": 0x13,
    "mouse4": 0x05,
    "mouse5": 0x06,
}
# The same keys by the names the program presses keys by (``input.keys``): a
# key the program itself holds down, for a button, is not the user talking.
PRESSED_AS = {
    "rctrl": "ControlRight",
    "ralt": "AltRight",
    "rshift": "ShiftRight",
    "caps": "CapsLock",
    "scroll": "ScrollLock",
    "pause": "Pause",
}
# The states in which a command can be said.
HEARS = ("ready", "listening")
# A check of a command in the editor keeps so many tries, with their sound,
# and ends by itself when the page has not asked about it for so many seconds,
# or when nothing was said for so many: a page that was closed, or left open
# and forgotten, must not leave the voice pressing nothing.
TRIES = 8
CHECK_LIVES = 5.0
CHECK_IDLE = 180.0
# How often, in seconds, the listener looks whether a microphone came or went.
LOOK_FOR_MICROPHONES = 2.0
# How long, in seconds, until a microphone that could not be opened is tried again.
TRY_AGAIN = 15.0


@dataclass(frozen=True)
class Model:
    """A model of the engine, as it is fetched: nothing but this very file is taken."""

    name: str
    url: str
    size: int
    sha256: str


# Apache 2.0, from the makers of Vosk. Chosen by trial, like the engine.
RUSSIAN = Model(
    name="vosk-model-small-ru-0.22",
    url="https://alphacephei.com/vosk/models/vosk-model-small-ru-0.22.zip",
    size=46_236_750,
    sha256="961d5ff98a17f4aa6de69864d0aa71fa5bac682301d2b5d17a3f24c5c99a46d4",
)


def key_down(name: str) -> bool:
    """Whether the key is held right now, in whatever window."""
    if sys.platform != "win32" or name not in KEYS:
        return False
    import ctypes

    return bool(ctypes.windll.user32.GetAsyncKeyState(KEYS[name]) & 0x8000)


def engine_folder() -> Path:
    """Where the libraries of Vosk lie: in the program that was built, or in
    the package that is installed next to the source."""
    if getattr(sys, "frozen", False):
        return Path(sys._MEIPASS) / "vosk"  # noqa: SLF001
    found = importlib.util.find_spec("vosk")
    if found is None or not found.submodule_search_locations:
        raise OSError("the engine of the voice is not installed")
    return Path(found.submodule_search_locations[0])


@functools.cache
def _library():
    """The library of Vosk and the description of its functions, which its
    package keeps in a file of its own: that file alone is loaded."""
    folder = engine_folder()
    described = importlib.util.spec_from_file_location("_vosk_cffi", folder / "vosk_cffi.py")
    module = importlib.util.module_from_spec(described)
    described.loader.exec_module(module)
    os.add_dll_directory(str(folder))  # the library has three more next to it
    library = module.ffi.dlopen(str(folder / "libvosk.dll"))
    library.vosk_set_log_level(-1)
    return module.ffi, library


def _sounddevice():
    """The library that reads the microphone, with the PortAudio the program
    carries: the one built without ASIO. A PC where someone asked sounddevice
    for the other one, with ``SD_ENABLE_ASIO``, would look for a file the
    program does not have."""
    os.environ.pop("SD_ENABLE_ASIO", None)
    import sounddevice

    return sounddevice


def engine_ready() -> bool:
    """Whether this copy of the program can hear at all: the libraries of the
    engine and of the sound are there, and Windows loads them. No microphone
    is opened for that."""
    try:
        _library()
        _sounddevice()
    except Exception:
        log.info("The engine of the voice is not here", exc_info=True)
        return False
    return True


class Engine:
    """Vosk with one model: says which of the phrases it is given was said."""

    def __init__(self, model: Path) -> None:
        self._ffi, self._lib = _library()
        self._model = self._lib.vosk_model_new(str(model).encode("utf-8"))
        if self._model == self._ffi.NULL:
            raise OSError(f"the model in {model.name} could not be read")

    def knows(self, word: str) -> bool:
        """Whether the word is one the model can hear at all."""
        return self._lib.vosk_model_find_word(self._model, word.encode("utf-8")) >= 0

    def hear(self, sound: bytes, phrases: list[str] | None) -> str:
        """The words that were said in ``sound`` (16 kHz, 16 bit, one channel),
        of those the phrases have: nothing else can come out. Without phrases,
        whatever the model itself takes the sound for, of all the words it knows."""
        if phrases is None:
            recognizer = self._lib.vosk_recognizer_new(self._model, float(RATE))
        else:
            listened = json.dumps([*phrases, "[unk]"], ensure_ascii=False).encode("utf-8")
            recognizer = self._lib.vosk_recognizer_new_grm(self._model, float(RATE), listened)
        if recognizer == self._ffi.NULL:
            raise OSError("the engine could not listen for these phrases")
        try:
            self._lib.vosk_recognizer_accept_waveform(recognizer, sound, len(sound))
            result = self._ffi.string(self._lib.vosk_recognizer_final_result(recognizer))
        finally:
            self._lib.vosk_recognizer_free(recognizer)
        return " ".join(json.loads(result.decode("utf-8"))["text"].replace("[unk]", " ").split())


def fetch_model(model: Model, into: Path, progress: Callable[[int], None]) -> None:
    """Downloads the model and unpacks it into ``into``. It is taken only when
    it is, byte for byte, the file the program was made with: whatever else
    comes from that address is thrown away. An OSError or ValueError says why."""
    import truststore

    into.mkdir(parents=True, exist_ok=True)
    archive = into / f"{model.name}.zip.part"
    unpacked = into / f"{model.name}.new"
    request = urllib.request.Request(model.url, headers={"User-Agent": f"GameRemote/{__version__}"})
    # Windows checks the certificate, as it does for the question to GitHub.
    context = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    digest, got = hashlib.sha256(), 0
    try:
        with (
            urllib.request.urlopen(request, timeout=30, context=context) as reply,
            archive.open("wb") as out,
        ):
            while got <= model.size and (chunk := reply.read(1 << 16)):
                got += len(chunk)
                digest.update(chunk)
                out.write(chunk)
                progress(got)
        if got != model.size or digest.hexdigest() != model.sha256:
            raise ValueError("what was downloaded is not the model that was expected")
        shutil.rmtree(unpacked, ignore_errors=True)
        with zipfile.ZipFile(archive) as packed:
            packed.extractall(unpacked)
        shutil.rmtree(into / model.name, ignore_errors=True)
        os.replace(unpacked / model.name, into / model.name)
    finally:
        archive.unlink(missing_ok=True)
        shutil.rmtree(unpacked, ignore_errors=True)


def microphones() -> list[str]:
    """The names of the microphones, as Windows lists them right now. Empty
    when there is none, or nothing to ask."""
    return [name for name in sound_devices("In") if name]


@contextlib.contextmanager
def open_microphone(name: str | None, take: Callable[[bytes], None]) -> Iterator[None]:
    """Hears the microphone called ``name``, or else the one Windows uses by
    default, and gives ``take`` what it hears, block by block."""
    sounddevice = _sounddevice()

    # The library reads the list of devices once. Read anew, it has the
    # microphone that was turned on since, and the one Windows uses now.
    # It may not be running: when it could not be started the last time.
    with contextlib.suppress(sounddevice.PortAudioError):
        sounddevice._terminate()  # noqa: SLF001
    sounddevice._initialize()  # noqa: SLF001
    device = None
    if name:
        ours = sounddevice.query_hostapis(sounddevice.default.hostapi)["devices"]
        every = sounddevice.query_devices()
        device = next((index for index in ours if every[index]["name"] == name), None)
    with sounddevice.RawInputStream(
        samplerate=RATE,
        channels=1,
        dtype="int16",
        blocksize=BLOCK,
        device=device,
        callback=lambda block, frames, when, status: take(bytes(block)),
    ):
        yield


def as_wav(sound: bytes) -> bytes:
    """The sound as a file a browser plays."""
    out = io.BytesIO()
    with wave.open(out, "wb") as packed:
        packed.setnchannels(1)
        packed.setsampwidth(2)
        packed.setframerate(RATE)
        packed.writeframes(sound)
    return out.getvalue()


def loudness(sound: bytes) -> float:
    """How loud the loudest moment of the sound is, from 0 to 1."""
    samples = array.array("h", sound[: len(sound) // 2 * 2])
    return max(max(samples, default=0), -min(samples, default=0)) / 32768


class Listener(threading.Thread):
    """Hears the microphone while ``talking`` says so and has the button
    pressed whose command was said.

    ``engine`` makes the engine (it takes a moment, so the thread does it);
    ``microphone`` opens the microphone with a function to give the sound to;
    ``commands`` gives what can be said now, each a button and a phrase;
    ``press`` presses a button, for the phrase of its that was said, and
    returns why it did not, or None, or "stopped" when the command ended a
    macro that ran;
    ``state`` is told what the listener does, ``said`` what it heard, with
    the sound it heard it in;
    ``devices`` gives the microphones that are there: when they change, the
    microphone is opened anew, for the one to hear may be another now."""

    def __init__(
        self,
        engine: Callable[[], Engine],
        microphone: Callable[[Callable[[bytes], None]], contextlib.AbstractContextManager],
        talking: Callable[[], bool],
        commands: Callable[[], list[tuple[object, str]]],
        press: Callable[[object, str], str | None],
        state: Callable[[str, str], None],
        said: Callable[[dict, bytes], None],
        devices: Callable[[], object] = lambda: None,
    ) -> None:
        super().__init__(name="voice", daemon=True)
        self._engine, self._microphone, self._talking = engine, microphone, talking
        self._devices = devices
        self._commands, self._press, self._state, self._said = commands, press, state, said
        self._quit = threading.Event()
        self._on = False

    def stop(self) -> None:
        self._quit.set()

    def run(self) -> None:
        try:
            engine = self._engine()
        except Exception as error:
            log.exception("The engine of the voice did not start")
            self._state("failed", str(error))
            return
        before: collections.deque[bytes] = collections.deque(maxlen=BEFORE)
        taken: list[bytes] = []

        def take(block: bytes) -> None:
            (taken if self._on else before).append(block)

        told = None  # the last trouble with the microphone that went into the log
        while not self._quit.is_set():
            there = self._devices()
            try:
                with self._microphone(take):
                    self._state("ready", "")
                    told = None
                    looked = time.monotonic()
                    while not self._quit.wait(0.01):
                        if not self._talking():
                            if time.monotonic() - looked < LOOK_FOR_MICROPHONES:
                                continue
                            looked = time.monotonic()
                            if self._devices() != there:
                                break  # a headset was turned on, or off
                            continue
                        # Asked twice: a key the program presses itself looks
                        # like the user's for the moment it takes to be told so.
                        if self._quit.wait(0.01) or not self._talking():
                            continue
                        taken[:] = list(before)
                        self._on = True
                        began = time.monotonic()
                        # A set switched while the user speaks must never receive
                        # a phrase intended for the previous set. The hub checks
                        # that the original set is still active before pressing.
                        try:
                            commands = self._commands()
                        except Exception:
                            log.exception("Could not read voice commands")
                            commands = []
                        self._state("listening", "")
                        while self._held() and time.monotonic() - began < LONGEST:
                            time.sleep(0.01)
                        long_enough = time.monotonic() - began >= SHORTEST
                        self._quit.wait(AFTER)
                        self._on = False
                        if long_enough:  # else the key was only touched: nothing was said
                            self._hear(engine, b"".join(taken), commands)
                        while self._held():  # a key that stays down says nothing new
                            time.sleep(0.01)
                        self._state("ready", "")
            except Exception as error:  # the microphone is gone, or never was there
                if str(error) != told:  # tried again and again, it is told once
                    log.exception("The microphone could not be heard")
                    told = str(error)
                self._state("no_microphone", str(error))
                # Tried again when a microphone comes or goes, and now and
                # then anyway: one that was just turned on may not be ready.
                failed = time.monotonic()
                while (
                    not self._quit.wait(LOOK_FOR_MICROPHONES)
                    and self._devices() == there
                    and time.monotonic() - failed < TRY_AGAIN
                ):
                    pass

    def _held(self) -> bool:
        return self._talking() and not self._quit.is_set()

    def _hear(self, engine: Engine, sound: bytes, commands: list[tuple[object, str]]) -> None:
        try:
            listened = grammar([phrase for _, phrase in commands], engine.knows)
            text = engine.hear(sound, listened) if commands else ""
            known = set(listened)
            usable = [(key, phrase) for key, phrase in commands if phrase in known]
            button = heard(text, usable)
            reason = None
            if button is not None:
                mine = [phrase for key, phrase in usable if key == button]
                reason = self._press(button, nearest(text, mine))
        except Exception:
            log.exception("A command could not be heard")
            return
        self._said(
            {
                "time": time.time(),
                "text": text,
                "loudness": round(loudness(sound), 3),
                # Without a game whose window is active nothing can be said.
                "game": bool(commands),
                "button": button.button if isinstance(button, VoiceTarget) else button,
                "reason": reason,
            },
            sound,
        )


class Voice:
    """The voice of the program: whether it listens, with what, and what it
    heard last. ``settings`` gives the choices of the user (``voice``,
    ``voice_key``, ``voice_microphone``, ``voice_reply``); ``commands`` and
    ``press`` are the hub's, as ``Listener`` takes them; ``reply`` gives what
    is said when a button was pressed, and ``speaker`` says it; ``talking``
    tells whether a phone holds its "talk" button, which is as good as the
    key; ``hears`` is told when commands begin and cease to be heard, and
    ``heard`` after every command: None, or why it pressed nothing
    ("not_focused" outside a game, "unheard", or what ``press`` returned);
    ``panel_commands`` gives the commands of one panel, whatever window is
    active, for the check of a command in the editor."""

    def __init__(
        self,
        folder: Path,
        settings: Callable[[], object],
        commands: Callable[[], list[tuple[object, str]]],
        press: Callable[[object, str], str | None],
        model: Model = RUSSIAN,
        fetch: Callable[[Model, Path, Callable[[int], None]], None] = fetch_model,
        engine: Callable[[Path], Engine] = Engine,
        microphone: Callable[..., contextlib.AbstractContextManager] = open_microphone,
        key: Callable[[str], bool] = key_down,
        reply: Callable[[object], str] = lambda button: "",
        speaker: Speaker | None = None,
        talking: Callable[[], bool] = lambda: False,
        hears: Callable[[bool], None] = lambda on: None,
        heard: Callable[[str | None], None] = lambda why: None,
        panel_commands: Callable[[str], list[tuple[object, str]]] = lambda panel: [],
    ) -> None:
        self.folder, self.model = folder, model
        self._heard, self._panel_commands = heard, panel_commands
        # The button whose command the editor checks, when the page asked last,
        # and what was heard since: see ``check``.
        # It has a lock of its own: the page asks about it in the loop that
        # serves the phones, which must not wait for a listener to stop.
        self._check_lock = threading.RLock()
        self._check: tuple[str, str] | None = None
        self._check_asked = self._check_tried = 0.0
        self._check_watch: threading.Thread | None = None
        self._checked_now: tuple[str, str] | None = None
        self.tries: list[dict] = []
        self._sounds: dict[int, bytes] = {}
        self._numbers = itertools.count(1)
        self._reply, self._speaker = reply, speaker
        self._talking, self._hears, self._state = talking, hears, "off"
        self._settings, self._commands, self._press = settings, commands, press
        self._fetch, self._make_engine, self._microphone, self._key = fetch, engine, microphone, key
        self._lock = threading.RLock()
        self._fetching = False
        self._listener: Listener | None = None
        self._engine: Engine | None = None
        self.detail = ""
        self.fetched = 0
        self.last: dict | None = None

    @property
    def state(self) -> str:
        """off, no_model, fetching, starting, ready, listening, no_microphone, failed"""
        return self._state

    @state.setter
    def state(self, state: str) -> None:
        was, self._state = self._state, state
        if (was in HEARS) != (state in HEARS):
            self._hears(state in HEARS)

    def has_model(self) -> bool:
        return (self.folder / self.model.name / "am" / "final.mdl").is_file()

    def knows(self) -> Callable[[str], bool] | None:
        """Asks the engine whether it knows a word; None while it is not there."""
        return self._engine.knows if self._engine else None

    def apply(self) -> None:
        """Brings the listening in line with the settings: when the program
        starts, when a setting changes, when the model has come."""
        with self._lock:
            self._stop_listener()
            user = self._settings()
            if not user.voice:
                self.state, self.detail = "off", ""
            elif self._fetching:
                self.state = "fetching"
            elif not self.has_model():
                self.state = "no_model"
            else:
                self.state, self.detail = "starting", ""
                self._listener = Listener(
                    self._load,
                    functools.partial(self._microphone, user.voice_microphone),
                    lambda: self._talking() or self._key(self._settings().voice_key),
                    self._commands_now,
                    self._press_now,
                    self._tell,
                    self._remember,
                    microphones,
                )
                self._listener.start()

    def stop(self) -> None:
        with self._lock:
            self._stop_listener()

    def _stop_listener(self) -> None:
        if self._listener is not None:
            self._listener.stop()
            self._listener.join(timeout=2)
            self._listener = None

    def _load(self) -> Engine:
        if self._engine is None:
            self._engine = self._make_engine(self.folder / self.model.name)
        return self._engine

    def _tell(self, state: str, detail: str) -> None:
        # A listener that was stopped has nothing to say about the one after it.
        if threading.current_thread() is self._listener:
            self.state, self.detail = state, detail
            if state == "listening" and self._speaker:
                self._speaker.hush()  # while the user speaks, the program does not

    # -- the check of a command -------------------------------------------------
    # The editor has a command said several times to see how it is heard. While
    # that goes on, what is said is matched with the commands of the panel of
    # that button in whatever window, nothing is pressed and nothing answered,
    # and the sound of every try is kept for the page to play.

    def check(self, button: tuple[str, str] | None) -> None:
        """Begins to check the command of a button, or ends the check."""
        with self._check_lock:
            self._check = button
            self._check_asked = self._check_tried = time.monotonic()
            self.tries, self._sounds = [], {}
            if button and self._check_watch is None:
                self._check_watch = threading.Thread(
                    target=self._watch_check, name="voice-check", daemon=True
                )
                self._check_watch.start()

    def checked(self) -> tuple[str, str] | None:
        """The button whose command is checked now, if the page still asks
        and something was said of late."""
        now = time.monotonic()
        if self._check and (
            now - self._check_asked > CHECK_LIVES or now - self._check_tried > CHECK_IDLE
        ):
            self.check(None)
        return self._check

    def _watch_check(self) -> None:
        """Ends a check that is over even when nobody says a word after it:
        what the microphone heard is not kept longer than the check."""
        while True:
            time.sleep(min(CHECK_LIVES, CHECK_IDLE) / 5)
            with self._check_lock:
                if self.checked() is None:
                    self._check_watch = None
                    return

    def check_status(self) -> dict:
        """What the page shows of the check. Asking keeps the check going."""
        with self._check_lock:
            if self._check:
                self._check_asked = time.monotonic()
            return {"button": self._check, "state": self.state, "tries": list(self.tries)}

    def sound(self, number: int) -> bytes | None:
        """What the microphone heard in a try of the check."""
        return self._sounds.get(number)

    def _commands_now(self) -> list[tuple[object, str]]:
        self._checked_now = self.checked()
        if self._checked_now:
            return self._panel_commands(self._checked_now[0])
        return self._commands()

    def _press_now(self, button: object, phrase: str) -> str | None:
        return None if self._checked_now or self.checked() else self._press(button, phrase)

    def _tried(self, said: dict, sound: bytes) -> None:
        try:
            # A phone whose "talk" button was held for the try is told nothing,
            # and is not taken for the one that says the next command.
            self._heard(None)
        except Exception:
            log.exception("The phones could not be told of a try of the check")
        try:
            # Without the commands to choose of: so the user sees what the
            # words sound like to the model, and why a command is not heard.
            alone = self._engine.hear(sound, None) if self._engine else ""
        except Exception:
            log.exception("A try of the check could not be heard")
            alone = ""
        with self._check_lock:
            if self._check != self._checked_now:
                return  # the check ended while this was said
            number = next(self._numbers)
            self._check_tried = time.monotonic()
            self.tries.append(
                {
                    "id": number,
                    "text": said["text"],
                    "alone": alone,
                    "button": said["button"],
                    "loudness": said["loudness"],
                }
            )
            self._sounds[number] = sound
            for old in self.tries[:-TRIES]:
                self._sounds.pop(old["id"], None)
            del self.tries[:-TRIES]

    def _remember(self, said: dict, sound: bytes = b"") -> None:
        if self._checked_now:
            self._tried(said, sound)
            return
        self.last = said
        stopped = said["reason"] == "stopped"  # a macro was ended: no phrase for that
        if not said["game"]:
            why = "not_focused"
        elif said["button"] is None:
            why = "unheard"
        else:
            why = None if stopped else said["reason"]
        try:
            self._heard(why)
            how = self._settings().voice_reply
            # Outside a game the key is a key like any other: nothing is answered aloud.
            if self._speaker is None or how == "off" or not said["game"]:
                return
            if how == "sound" or stopped:
                self._speaker.say("", good=not why)
            elif why:
                self._speaker.say(REFUSED.get(why, REFUSED["pressed_nothing"]), good=False)
            else:
                self._speaker.say(self._reply(said["button"]))
        except Exception:
            log.exception("A command could not be answered")

    def fetch(self) -> None:
        """Starts fetching the model; ``state`` and ``fetched`` tell how it goes."""
        with self._lock:
            if self._fetching:  # whatever was turned off and on since it began
                return
            self._fetching, self.detail, self.fetched = True, "", 0
            if self.state != "off":
                self.state = "fetching"

        def work() -> None:
            why = ""
            try:
                self._fetch(self.model, self.folder, self._count)
            except Exception as error:
                log.exception("The model of the voice was not fetched")
                why = str(error)
            with self._lock:
                self._fetching = False
                self.apply()  # looks at the settings and at the folder again
                if self.state == "no_model":
                    self.detail = why

        threading.Thread(target=work, name="voice-model", daemon=True).start()

    def _count(self, got: int) -> None:
        self.fetched = got

    def status(self) -> dict:
        """What the page of the PC shows about the voice."""
        return {
            "state": self.state,
            "detail": self.detail,
            "model": {
                "name": self.model.name,
                "size": self.model.size,
                "from": urllib.parse.urlparse(self.model.url).hostname,
                "fetched": self.fetched,
            },
            "last": self.last,
        }
