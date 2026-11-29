"""Answers aloud: says a phrase with a voice that Windows has, or else makes a
short sound. The voices are those of Windows itself (SAPI), so nothing is
fetched and nothing is added to the program.
"""

from __future__ import annotations

import array
import html
import logging
import math
import queue
import re
import sys
import threading
import wave
from collections.abc import Callable
from pathlib import Path

log = logging.getLogger(__name__)

# The languages a phrase can be in, with the codes Windows lists the voices by.
LANGUAGES = {"ru": ("419",), "en": ("409", "809", "9")}
# What is said when a command pressed nothing, by the reason. In Russian, as
# the commands are for now.
REFUSED = {
    "unheard": "Команда не понята",
    "pressed_nothing": "Нажать не получилось",
    # A toggle was told to be what it is: no key was pressed.
    "already": "Уже сделано",
}
# Speak does not wait for the end; what was being said is cut off; the text
# is the name of a sound file; the text has marks.
_ASYNC, _PURGE, _FILE, _XML = 1, 2, 4, 8
# Where the functions stand in the interfaces of Windows: of ISpVoice, of
# ISpMMSysAudio, and of every interface.
_SET_OUTPUT, _SPEAK, _SET_DEVICE, _RELEASE = 13, 20, 27, 2
# The sounds that say "pressed" and "not pressed": hertz and seconds.
SOUNDS = {True: (880, 0.09), False: (220, 0.2)}


def language_of(text: str) -> str:
    return "ru" if re.search("[а-яё]", text, re.IGNORECASE) else "en"


def voices() -> dict[str, str]:
    """The voices Windows has: the code of a language and the name of a voice of it."""
    import winreg

    found: dict[str, str] = {}
    try:
        with winreg.OpenKey(
            winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Speech\Voices\Tokens"
        ) as tokens:
            for index in range(winreg.QueryInfoKey(tokens)[0]):
                with winreg.OpenKey(tokens, winreg.EnumKey(tokens, index) + r"\Attributes") as one:
                    name = winreg.QueryValueEx(one, "Name")[0]
                    for code in winreg.QueryValueEx(one, "Language")[0].split(";"):
                        found.setdefault(code.strip().lower(), name)
    except OSError:
        log.info("The voices of Windows could not be listed", exc_info=True)
    return found


def voice_for(text: str, having: dict[str, str]) -> str | None:
    """The name of a voice that can say the text; None when Windows has none."""
    return next((having[code] for code in LANGUAGES[language_of(text)] if code in having), None)


def marked(text: str, voice: str, volume: int = 100) -> str:
    """The text as Windows is given it: with the voice to say it by."""
    said = f'<voice required="Name={html.escape(voice, quote=True)}">{html.escape(text)}</voice>'
    return f'<volume level="{volume}">{said}</volume>'


def sound_devices(kind: str) -> list[str]:
    """What Windows can hear with ("In") or play sound through ("Out") right
    now, by name, in the order Windows numbers them; a name that could not be
    read is empty. Empty without Windows."""
    if sys.platform != "win32":
        return []
    import ctypes

    # ponytail: this list of Windows cuts a name at 31 letters. The whole names
    # need another interface of Windows.
    class Described(ctypes.Structure):
        _pack_ = 1
        _fields_ = [("before", ctypes.c_byte * 8), ("name", ctypes.c_wchar * 32)]
        _fields_ += [("after", ctypes.c_byte * (8 if kind == "In" else 12))]

    winmm = ctypes.WinDLL("winmm")
    describe = getattr(winmm, f"wave{kind}GetDevCapsW")
    describe.argtypes = [ctypes.c_size_t, ctypes.c_void_p, ctypes.c_uint]
    names = []
    for number in range(getattr(winmm, f"wave{kind}GetNumDevs")()):
        one = Described()
        failed = describe(number, ctypes.byref(one), ctypes.sizeof(one))
        names.append("" if failed else one.name)
    return names


def outputs() -> list[str]:
    """What the answer can sound through: the number of a device is its place here."""
    return sound_devices("Out")


def write_sound(path: Path, hertz: int, seconds: float, rate: int = 22050) -> None:
    """A short tone as a sound file, with soft ends so that it does not click."""
    count = int(rate * seconds)
    samples = array.array(
        "h",
        (
            int(
                9000 * min(1, i / 200, (count - i) / 200) * math.sin(2 * math.pi * hertz * i / rate)
            )
            for i in range(count)
        ),
    )
    with wave.open(str(path), "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        out.writeframes(samples.tobytes())


class WindowsVoice:
    """The speech of Windows, for the thread that makes this. An OSError says
    it is not there, or that it could not do what was asked."""

    def __init__(self) -> None:
        import ctypes

        self._c = ctypes
        self._ole32 = ctypes.OleDLL("ole32")
        self._ole32.CoInitializeEx(None, 0)  # 0: the thread waits in a queue, not for messages
        self.voice = self._made(
            "{96749377-3391-11D2-9EE3-00C04F797396}",  # SpVoice
            "{6C44DF74-72B9-4992-A1EC-EF996E0422D4}",  # ISpVoice
        )

    def _made(self, of: str, seen_as: str):
        c = self._c

        def guid(text: str):
            made = (c.c_byte * 16)()
            self._ole32.CLSIDFromString(c.c_wchar_p(text), made)
            return made

        thing = c.c_void_p()
        # 23: in whatever way Windows runs it.
        self._ole32.CoCreateInstance(guid(of), None, 23, guid(seen_as), c.byref(thing))
        return thing

    def _do(self, thing, place: int, *given: tuple[object, object]) -> None:
        """Calls the function that stands at ``place`` in the interface of
        ``thing``, with the values given, each with its kind."""
        c = self._c
        functions = c.cast(thing, c.POINTER(c.POINTER(c.c_void_p))).contents
        kinds = [kind for kind, _ in given]
        c.WINFUNCTYPE(c.HRESULT, c.c_void_p, *kinds)(functions[place])(
            thing, *[value for _, value in given]
        )

    def speak(self, text: str, flags: int) -> None:
        c = self._c
        self._do(self.voice, _SPEAK, (c.c_wchar_p, text), (c.c_ulong, flags), (c.c_void_p, None))

    def play_through(self, number: int | None) -> None:
        """Speaks through the device Windows gives this number (see
        ``outputs``); through the one Windows uses by default when None."""
        c = self._c
        if number is None:
            self._do(self.voice, _SET_OUTPUT, (c.c_void_p, None), (c.c_int, 1))
            return
        device = self._made(
            "{A8C680EB-3D32-11D2-9EE7-00C04F797396}",  # SpMMAudioOut
            "{15806F6E-1D70-4B48-98E6-3B1A007509AB}",  # ISpMMSysAudio
        )
        try:
            self._do(device, _SET_DEVICE, (c.c_uint, number))
            self._do(self.voice, _SET_OUTPUT, (c.c_void_p, device), (c.c_int, 1))
        finally:
            self._do(device, _RELEASE)  # the voice keeps it for itself


class Speaker:
    """Says the answers, one after another, in a thread of its own; a new
    answer cuts off the one before it. Does nothing where there is no Windows.

    ``folder`` is where the two sounds are kept; ``output`` gives the name of
    the device to speak through (of ``outputs``), or None for the one Windows
    uses by default."""

    def __init__(self, folder: Path, output: Callable[[], str | None] = lambda: None) -> None:
        self._folder, self._output = folder, output
        self._asked: queue.SimpleQueue[tuple[str, bool] | None] = queue.SimpleQueue()
        self._thread: threading.Thread | None = None

    def say(self, text: str, good: bool = True) -> None:
        """Says the text; without a text, or without a voice of its language,
        makes a sound: a high one when all is well, a low one when not."""
        self._ask((text, good))

    def hush(self) -> None:
        """Stops talking: the user is about to speak."""
        if self._thread is not None:
            self._ask(None)

    def _ask(self, what: tuple[str, bool] | None) -> None:
        if sys.platform != "win32":
            return
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name="voice-answer", daemon=True)
            self._thread.start()
        self._asked.put(what)

    def _run(self) -> None:
        import winsound

        having = voices()
        try:
            voice = WindowsVoice()
            self._folder.mkdir(parents=True, exist_ok=True)
            for good, (hertz, seconds) in SOUNDS.items():
                write_sound(self._sound(good), hertz, seconds)
        except OSError:
            log.exception("Windows has no speech: the answers are sounds")
            voice = None
        unknown = object()
        through: object = unknown  # the device the voice speaks through now
        while True:
            what = self._asked.get()
            try:
                if voice is None:
                    if what:
                        winsound.Beep(SOUNDS[what[1]][0], int(SOUNDS[what[1]][1] * 1000))
                    continue
                if what is None:
                    voice.speak("", _ASYNC | _PURGE)
                    continue
                wanted = self._output()
                if wanted != through:
                    names = outputs()
                    voice.play_through(names.index(wanted) if wanted in names else None)
                    # A device that is not there now is looked for again the
                    # next time: a headset may be turned on later.
                    through = wanted if wanted is None or wanted in names else unknown
                text, good = what
                name = voice_for(text, having) if text else None
                if name:
                    voice.speak(marked(text, name), _ASYNC | _PURGE | _XML)
                else:
                    voice.speak(str(self._sound(good)), _ASYNC | _PURGE | _FILE)
            except (OSError, RuntimeError, ValueError):  # no sound device, for one
                log.exception("An answer could not be said")
                through = unknown

    def _sound(self, good: bool) -> Path:
        return self._folder / ("answer-yes.wav" if good else "answer-no.wav")
