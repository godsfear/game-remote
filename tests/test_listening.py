"""The voice: hearing a command while a key is held, and pressing its button."""

import asyncio
import contextlib
import hashlib
import io
import json
import sys
import threading
import time
import wave
import zipfile
from pathlib import Path
from types import SimpleNamespace

import pytest
from conftest import wait_for

from game_remote import listening
from game_remote.input import Combo
from game_remote.input.keys import SCAN_CODES
from game_remote.input.windows import ForegroundInfo
from game_remote.listening import BLOCK, Engine, Listener, Model, Voice, fetch_model, loudness
from game_remote.saying import language_of, marked, outputs, voice_for, write_sound

MODEL_HERE = Path(__file__).parents[1] / ".voice-bench" / "vosk-ru" / "vosk-model-small-ru-0.22"
SPOKEN = Path(__file__).parents[1] / ".voice-bench" / "tts"


class FakeEngine:
    """Hears what it is told to hear, and knows every word but one."""

    def __init__(self, text=""):
        self.text, self.listened = text, None

    def knows(self, word):
        return word != "витол"

    def hear(self, sound, phrases):
        if phrases is None:
            return "шоссе"  # what the model takes the sound for by itself
        self.listened = phrases
        return self.text


@contextlib.contextmanager
def sounding(take):
    """A microphone that hears a steady tone for as long as it is open."""
    done = threading.Event()

    def pump():
        while not done.wait(0.001):
            take(b"\x00\x10" * BLOCK)

    thread = threading.Thread(target=pump, daemon=True)
    thread.start()
    try:
        yield
    finally:
        done.set()
        thread.join()


def listener(engine, commands, key, pressed, states, said, microphone=sounding, **more):
    return Listener(
        lambda: engine,
        microphone,
        lambda: key["down"],
        lambda: commands,
        more.pop("press", lambda button, phrase: pressed.append(button)),
        lambda state, detail: states.append(state),
        lambda what, sound: said.append(what),
        **more,
    )


def say(key, states, seconds=0.4):
    """Holds the key for a moment, as someone who says a command does."""
    wait_for(lambda: "ready" in states)
    key["down"] = True
    time.sleep(seconds)
    key["down"] = False


def test_a_command_said_while_the_key_is_held_presses_its_button():
    commands = [
        (("x4", "gear"), "шасси"),
        (("x4", "vtol"), "включить витол"),
        (("x4", "map"), "карта"),
    ]
    engine, key = FakeEngine("шасси"), {"down": False}
    pressed, states, said = [], [], []
    thread = listener(engine, commands, key, pressed, states, said)
    thread.start()
    try:
        say(key, states)
        wait_for(lambda: said)
    finally:
        thread.stop()
        thread.join(2)
    assert pressed == [("x4", "gear")] and states[:2] == ["ready", "listening"]
    assert said[0]["text"] == "шасси" and said[0]["button"] == ("x4", "gear")
    assert said[0]["game"] and said[0]["reason"] is None and 0.1 < said[0]["loudness"] < 0.2
    # The engine listened for the commands it knows, and for common words.
    assert engine.listened[:2] == ["шасси", "карта"] and "включить витол" not in engine.listened
    assert "давай" in engine.listened


def test_a_phrase_does_not_move_to_another_set_mid_recording():
    key, pressed, states, said = {"down": False}, [], [], []
    choices = [(("old", "gear"), "шасси")]
    thread = listener(FakeEngine("шасси"), choices, key, pressed, states, said)
    thread._commands = lambda: list(choices)
    thread.start()
    try:
        wait_for(lambda: "ready" in states)
        key["down"] = True
        wait_for(lambda: "listening" in states)
        choices[:] = [(("new", "gear"), "шасси")]
        time.sleep(0.4)
        key["down"] = False
        wait_for(lambda: said)
    finally:
        thread.stop()
        thread.join(2)
    # Only the original id goes to the hub, which can now refuse it.
    assert pressed == [("old", "gear")]


def test_the_button_is_pressed_for_the_phrase_that_was_said():
    commands = [(("x4", "light"), phrase) for phrase in ("свет", "включить свет", "выключить свет")]
    key, pressed, states, said = {"down": False}, [], [], []
    press = lambda button, phrase: pressed.append((button, phrase))  # noqa: E731
    thread = listener(
        FakeEngine("выключить свет"), commands, key, pressed, states, said, press=press
    )
    thread.start()
    try:
        say(key, states)
        wait_for(lambda: said)
    finally:
        thread.stop()
        thread.join(2)
    assert pressed == [(("x4", "light"), "выключить свет")]


@pytest.mark.parametrize("text", ["", "давай сейчас", "шасси карта", "включить"])
def test_what_is_no_command_presses_nothing(text):
    commands = [(("x4", "gear"), "шасси"), (("x4", "map"), "карта")]
    key, pressed, states, said = {"down": False}, [], [], []
    thread = listener(FakeEngine(text), commands, key, pressed, states, said)
    thread.start()
    try:
        say(key, states)
        wait_for(lambda: said)
    finally:
        thread.stop()
        thread.join(2)
    assert pressed == [] and said[0]["button"] is None and said[0]["text"] == text


def test_without_a_game_nothing_is_listened_for_and_a_touch_of_the_key_is_no_command():
    engine, key, pressed, states, said = FakeEngine("шасси"), {"down": False}, [], [], []
    thread = listener(engine, [], key, pressed, states, said)
    thread.start()
    try:
        say(key, states, seconds=0.05)  # too short to be a word
        time.sleep(0.4)
        assert said == []
        say(key, states)
        wait_for(lambda: said)
    finally:
        thread.stop()
        thread.join(2)
    assert pressed == [] and said[0]["game"] is False and engine.listened is None


def test_a_microphone_that_is_not_there_is_said_so():
    @contextlib.contextmanager
    def missing(take):
        raise OSError("no input device")
        yield

    states = []
    thread = listener(FakeEngine(), [], {"down": False}, [], states, [], microphone=missing)
    thread.start()
    wait_for(lambda: states)
    thread.stop()
    thread.join(2)
    assert states == ["no_microphone"] and not thread.is_alive()


def test_a_microphone_that_comes_later_is_heard(monkeypatch):
    monkeypatch.setattr(listening, "LOOK_FOR_MICROPHONES", 0.05)
    there, opened, states = [], [], []

    @contextlib.contextmanager
    def microphone(take):
        if not there:
            raise OSError("no input device")
        opened.append(list(there))
        yield

    thread = listener(
        FakeEngine(), [], {"down": False}, [], states, [], microphone, devices=lambda: list(there)
    )
    thread.start()
    try:
        wait_for(lambda: states == ["no_microphone"])
        there.append("Headset")  # turned on: it is opened
        wait_for(lambda: states == ["no_microphone", "ready"])
        there.append("Camera")  # one more: the one to hear may be another now
        wait_for(lambda: opened == [["Headset"], ["Headset", "Camera"]])
    finally:
        thread.stop()
        thread.join(2)
    assert not thread.is_alive()


def test_how_loud_a_sound_is():
    assert loudness(b"") == 0 and loudness(b"\x00\x40\x00\xc0") == 0.5


def settings(**choice):
    return SimpleNamespace(
        **(
            {
                "voice": False,
                "voice_key": "rctrl",
                "voice_microphone": None,
                "voice_reply": "speech",
            }
            | choice
        )
    )


def put_model(model, into, progress):
    progress(model.size)
    (into / model.name / "am").mkdir(parents=True)
    (into / model.name / "am" / "final.mdl").write_bytes(b"model")


def test_the_voice_listens_only_when_it_is_on_and_has_its_model(tmp_path):
    user = settings()
    opened, hears, phone = [], [], {"talks": False}

    @contextlib.contextmanager
    def microphone(name, take):
        opened.append(name)
        yield

    voice = Voice(
        tmp_path,
        lambda: user,
        lambda: [],
        lambda button: None,
        fetch=put_model,
        engine=lambda folder: FakeEngine(),
        microphone=microphone,
        key=lambda name: False,
        talking=lambda: phone["talks"],
        hears=hears.append,
    )
    voice.apply()
    assert voice.state == "off" and voice.knows() is None
    user.voice = True
    voice.apply()
    assert voice.state == "no_model" and opened == []
    voice.fetch()
    wait_for(lambda: voice.state == "ready")
    assert voice.fetched == voice.model.size and opened == [None]
    assert voice.knows()("шасси") and not voice.knows()("витол")
    # The "talk" button of a phone is as good as the key.
    phone["talks"] = True
    wait_for(lambda: voice.state == "listening")
    time.sleep(0.3)  # long enough to be a word
    phone["talks"] = False
    wait_for(lambda: voice.state == "ready" and voice.last is not None)
    # Another microphone is chosen: the voice listens to that one.
    user.voice_microphone = "USB"
    voice.apply()
    wait_for(lambda: voice.state == "ready" and opened == [None, "USB"])
    user.voice = False
    voice.apply()
    assert voice.state == "off"
    assert voice.status()["model"]["from"] == "alphacephei.com"
    # The phones were told each time commands began and ceased to be heard.
    assert hears == [True, False, True, False]


def test_a_command_is_checked_without_pressing_anything(tmp_path, monkeypatch):
    user, phone, pressed, heard = settings(voice=True), {"talks": False}, [], []
    put_model(listening.RUSSIAN, tmp_path, lambda got: None)
    voice = Voice(
        tmp_path,
        lambda: user,
        lambda: [],  # no game is active
        lambda button, phrase: pressed.append(button),
        engine=lambda folder: FakeEngine("шасси"),
        microphone=lambda name, take: sounding(take),
        key=lambda name: False,
        talking=lambda: phone["talks"],
        heard=heard.append,
        panel_commands=lambda panel: [((panel, "gear"), "шасси"), ((panel, "map"), "карта")],
    )

    def say():
        phone["talks"] = True
        wait_for(lambda: voice.state == "listening")
        time.sleep(0.3)
        phone["talks"] = False
        wait_for(lambda: voice.state == "ready")

    voice.apply()
    try:
        wait_for(lambda: voice.state == "ready")
        voice.check(("demo", "gear"))
        assert voice.check_status() == {"button": ("demo", "gear"), "state": "ready", "tries": []}
        say()
        wait_for(lambda: voice.tries)
        # Heard among the commands of its panel, in whatever window; nothing
        # is pressed, nothing answered, and the usual "heard last" stays.
        (first,) = voice.tries
        assert (first["text"], first["alone"], first["button"]) == (
            "шасси",
            "шоссе",
            ("demo", "gear"),
        )
        assert pressed == [] and voice.last is None
        # The phone that talked is told nothing, and is forgotten.
        assert heard == [None]
        sound = voice.sound(first["id"])
        with wave.open(io.BytesIO(listening.as_wav(sound))) as played:
            assert played.getframerate() == 16000 and played.readframes(10**6) == sound
        # Only the last tries are kept, with their sound.
        monkeypatch.setattr(listening, "TRIES", 1)
        say()
        wait_for(lambda: voice.tries and voice.tries[0]["id"] != first["id"])
        assert len(voice.tries) == 1 and voice.sound(first["id"]) is None
        # A page that asks no more ends the check: commands are commands again.
        monkeypatch.setattr(listening, "CHECK_LIVES", 0.0)
        say()
        wait_for(lambda: voice.last is not None)
        assert voice.check_status()["button"] is None and voice.tries == []
        assert voice.last["game"] is False and voice.sound(2) is None
    finally:
        voice.stop()


def test_a_check_ends_by_itself_and_keeps_no_sound(tmp_path, monkeypatch):
    def busy(why):
        raise TimeoutError("the hub did not answer")

    voice = Voice(
        tmp_path, lambda: settings(voice=True), list, print, heard=busy, engine=FakeEngine
    )
    voice._load()

    def tried():
        voice._checked_now = voice.checked()
        voice._remember({"text": "", "button": None, "loudness": 0.1}, b"sound")

    # The page was closed: nobody asks, and nobody says a word after it.
    monkeypatch.setattr(listening, "CHECK_LIVES", 0.1)
    voice.check(("demo", "gear"))
    tried()
    # A hub that does not answer takes nothing from the try.
    assert voice.sound(1) == b"sound" and voice.tries[0]["alone"] == "шоссе"
    # The page asks while the listening is started anew: it does not wait.
    with voice._lock:
        asked = threading.Thread(target=voice.check_status)
        asked.start()
        asked.join(1)
        assert not asked.is_alive()
    wait_for(lambda: voice._check is None and voice._check_watch is None)
    assert voice.tries == [] and voice.sound(1) is None
    # The page stays open and asks on, but nothing is said for long.
    monkeypatch.setattr(listening, "CHECK_LIVES", 5.0)
    monkeypatch.setattr(listening, "CHECK_IDLE", 0.2)
    voice.check(("demo", "gear"))
    tried()
    wait_for(lambda: voice.check_status()["button"] is None)
    assert voice.sound(2) is None


def test_a_model_that_did_not_come_is_said_so(tmp_path):
    def refused(model, into, progress):
        raise OSError("no network")

    voice = Voice(tmp_path, lambda: settings(voice=True), list, print, fetch=refused)
    voice.fetch()
    wait_for(lambda: voice.state == "no_model")
    assert voice.detail == "no network"


def test_the_model_is_fetched_once_whatever_is_turned_off_and_on_meanwhile(tmp_path):
    user, began, go = settings(voice=True), [], threading.Event()

    def slow(model, into, progress):
        began.append(1)
        go.wait(2)
        raise OSError("no network")

    voice = Voice(tmp_path, lambda: user, list, print, fetch=slow)
    voice.apply()
    voice.fetch()
    wait_for(lambda: began)
    user.voice = False
    voice.apply()
    assert voice.state == "off"
    user.voice = True
    voice.apply()
    assert voice.state == "fetching"  # it still comes: the page does not offer it again
    voice.fetch()
    user.voice = False
    go.set()
    wait_for(lambda: not voice._fetching)
    # It did not come while the voice was off: nothing is said about it.
    assert began == [1] and voice.state == "off"


def packed_model(name="tiny-model"):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr(f"{name}/am/final.mdl", b"model")
        archive.writestr(f"{name}/README", b"a model")
    data = out.getvalue()
    address = "https://example.org/tiny-model.zip"
    return data, Model(name, address, len(data), hashlib.sha256(data).hexdigest())


def test_the_model_is_taken_only_when_it_is_the_file_that_was_expected(tmp_path, monkeypatch):
    data, model = packed_model()
    monkeypatch.setattr("urllib.request.urlopen", lambda *a, **k: io.BytesIO(data))
    seen = []
    fetch_model(model, tmp_path, seen.append)
    assert (tmp_path / model.name / "am" / "final.mdl").read_bytes() == b"model"
    assert seen[-1] == model.size and [path.name for path in tmp_path.iterdir()] == [model.name]

    # Another file from the same address, of the same size or not, is thrown away.
    for other in (data[:-1] + b"!", data + b"more", data[:-10]):
        target = tmp_path / f"other-{len(other)}-{other[-1]}"
        monkeypatch.setattr(
            "urllib.request.urlopen", lambda *a, other=other, **k: io.BytesIO(other)
        )
        with pytest.raises(ValueError, match="not the model that was expected"):
            fetch_model(model, target, seen.append)
        assert list(target.iterdir()) == []


class FakeSpeaker:
    def __init__(self):
        self.said, self.heard = [], []

    def say(self, text, good=True):
        self.said.append((text, good))

    def hush(self):
        self.said.append("hush")


def test_a_command_is_answered_as_the_user_chose(tmp_path):
    user, speaker = settings(voice=True), FakeSpeaker()
    voice = Voice(
        tmp_path,
        lambda: user,
        list,
        print,
        reply=lambda button: "Фары активированы",
        speaker=speaker,
        heard=speaker.heard.append,
    )
    pressed = {"game": True, "button": ("demo", "lights"), "reason": None}
    for said in (
        pressed,
        pressed | {"reason": "not_focused"},
        pressed | {"button": None},
        # Outside a game the key is a key like any other: nothing is answered.
        pressed | {"game": False, "button": None},
        # A macro that was ended by its command: a sound, not its phrase again.
        pressed | {"reason": "stopped"},
        # A toggle that was told to be what it is: no key, and a phrase for that.
        pressed | {"reason": "already"},
    ):
        voice._remember(said)
    assert speaker.said == [
        ("Фары активированы", True),
        ("Нажать не получилось", False),
        ("Команда не понята", False),
        ("", True),
        ("Уже сделано", False),
    ]
    # Whoever held a "talk" button is told why nothing was pressed, each time.
    assert speaker.heard == [None, "not_focused", "unheard", "not_focused", None, "already"]
    # A sound says only whether the button was pressed; silence says nothing.
    user.voice_reply, speaker.said = "sound", []
    voice._remember(pressed)
    voice._remember(pressed | {"button": None})
    assert speaker.said == [("", True), ("", False)]
    user.voice_reply, speaker.said = "off", []
    voice._remember(pressed)
    assert speaker.said == [] and voice.last == pressed


def test_a_phrase_is_said_by_a_voice_of_its_language():
    having = {"419": "Irina", "809": "Hazel"}
    assert (language_of("Шасси"), language_of("Flight Ready"), language_of("VTOL вкл")) == (
        "ru",
        "en",
        "ru",
    )
    assert voice_for("Шасси выпущены", having) == "Irina"
    assert voice_for("Flight ready", having) == "Hazel"
    # Without a voice of the language the answer is a sound.
    assert voice_for("Шасси выпущены", {"409": "David"}) is None
    assert marked('a < "b"', 'Zira "x"') == (
        '<volume level="100"><voice required="Name=Zira &quot;x&quot;">'
        "a &lt; &quot;b&quot;</voice></volume>"
    )


def test_the_sound_of_an_answer_is_a_short_tone(tmp_path):
    write_sound(tmp_path / "yes.wav", 880, 0.09)
    with wave.open(str(tmp_path / "yes.wav")) as sound:
        heard = sound.readframes(sound.getnframes())
        assert (sound.getframerate(), sound.getnchannels(), sound.getsampwidth()) == (22050, 1, 2)
    # Not silence, not too loud, and silent at both ends.
    assert 0.2 < loudness(heard) < 0.4 and loudness(heard[:2]) < 0.01 > loudness(heard[-2:])
    assert all(isinstance(name, str) for name in outputs())


def test_recorded_command_cannot_press_a_new_binding_with_the_same_ids(state):
    path = state.store.root / "demo" / "panel.json"
    state.hub.foreground = lambda: ForegroundInfo(1, r"C:\Games\X4.exe", "", False)

    def bind(label, keys):
        button = {"id": "action", "label": label, "keys": keys}
        data = {"name": "X4", "window": "X4.exe", "buttons": [button]}
        path.write_text(json.dumps(data), encoding="utf-8")
        state.store.load()

    async def record():
        state.loop = asyncio.get_running_loop()
        try:
            bind("Пауза", "KeyP")
            ((command, phrase),) = await asyncio.to_thread(state.voice._commands)
            assert phrase == "пауза"
            bind("Карта", "KeyM")
            assert await asyncio.to_thread(state.voice._press, command, phrase) == "unknown_button"
            assert not state.backend.trace()
            ((command, phrase),) = await asyncio.to_thread(state.voice._commands)
            state.store.create("Other")
            assert await asyncio.to_thread(state.voice._press, command, phrase) is None
            assert "KeyM" in str(state.backend.trace())
        finally:
            state.loop = None

    asyncio.run(record())


def test_buttons_are_said_only_in_the_window_of_their_game(state, tmp_path):
    panel = tmp_path / "panels" / "demo" / "panel.json"
    data = json.loads(panel.read_text(encoding="utf-8"))
    data["buttons"] = [
        {
            "id": "gear",
            "label": "Gear",
            "keys": "KeyN",
            "type": "toggle",
            "voice": "шасси",
            "voice_on": "выпустить шасси",
            "voice_off": "убрать шасси",
            "reply": "Шасси выпущены",
            "reply_off": "Шасси убраны;Убрала",
        },
        {"id": "map", "label": "Карта", "keys": "KeyM"},
        {"id": "ping", "label": "Пинг", "keys": "KeyP", "type": "hold"},
    ]
    panel.write_text(json.dumps(data | {"format": 6}), encoding="utf-8")
    state.store.load()
    hub = state.hub
    # No window, no voice.
    assert hub.voice_commands() == []
    panel.write_text(json.dumps(data | {"format": 6, "window": "X4.exe"}), encoding="utf-8")
    state.store.load()
    hub.foreground = lambda: ForegroundInfo(1, r"C:\Games\X4.exe", "", False)
    assert hub.panel_commands("nope") == [] and len(hub.panel_commands("demo")) == 5
    assert [(target.button, phrase) for target, phrase in hub.voice_commands()] == [
        (("demo", "gear"), "шасси"),
        (("demo", "gear"), "выпустить шасси"),
        (("demo", "gear"), "убрать шасси"),
        (("demo", "map"), "карта"),
        (("demo", "ping"), "пинг"),
    ]

    async def said():
        assert await hub.press_by_voice("demo", "map") is None
        # A toggle is lit by it, and a button that is held is let go again.
        assert hub.voice_reply("demo", "map") == "Карта"  # no answer of its own: its label
        assert await hub.press_by_voice("demo", "gear") is None
        assert hub.voice_reply("demo", "gear") == "Шасси выпущены"
        assert await hub.press_by_voice("demo", "gear") is None
        assert hub.voice_reply("demo", "gear") in ("Шасси убраны", "Убрала")
        assert await hub.press_by_voice("demo", "gear", "шасси") is None
        # A toggle told to be what it is, is not pressed; told to be the
        # other, it is.
        assert await hub.press_by_voice("demo", "gear", "выпустить шасси") == "already"
        assert await hub.press_by_voice("demo", "gear", "убрать шасси") is None
        assert await hub.press_by_voice("demo", "gear", "убрать шасси") == "already"
        assert await hub.press_by_voice("demo", "gear", "выпустить шасси") is None
        assert hub.voice_reply("demo", "gear") == "Шасси выпущены"
        assert await hub.press_by_voice("demo", "ping") is None
        assert hub.voice_reply("demo", "gone") == ""
        await asyncio.sleep(0.05)
        # In another window nothing can be said, and what was heard is refused.
        hub.foreground = lambda: ForegroundInfo(2, r"C:\Windows\notepad.exe", "", False)
        assert hub.voice_commands() == []
        assert await hub.press_by_voice("demo", "map") == "not_focused"

    asyncio.run(said())
    trace = state.backend.trace()
    assert [event for event in trace if "KeyP" in str(event)] != [] and hub.voice.held == {}
    assert hub.lit[("demo", "gear")][1] is True and not state.controller.held_keys
    assert [(press["button"], press["voice"], press["ok"]) for press in hub.recent][::-1] == [
        ("Карта", True, True),
        ("Gear", True, True),
        ("Gear", True, True),
        ("Gear", True, True),
        ("Gear", True, False),  # it was so already
        ("Gear", True, True),
        ("Gear", True, False),
        ("Gear", True, True),
        ("Пинг", True, True),
        ("Карта", True, False),
    ]


@pytest.mark.skipif(
    sys.platform != "win32" or not MODEL_HERE.is_dir() or not SPOKEN.is_dir(),
    reason="needs the model and the spoken commands of the stand, which are not in the repository",
)
def test_the_engine_hears_spoken_commands():
    """Not for CI: the model weighs 45 MB. Run where the stand was run."""
    engine = Engine(MODEL_HERE)
    assert engine.knows("шасси") and engine.knows("взлёт") and not engine.knows("витол")
    listened = ["шасси", "карта", "свет", "давай", "сейчас"]
    for name, text in (("landing-gear", "шасси"), ("starmap", "карта"), ("headlights", "свет")):
        with wave.open(str(sorted(SPOKEN.glob(f"{name}-*.wav"))[0])) as file:
            sound = file.readframes(file.getnframes())
        assert engine.hear(sound, listened) == text
    # Without phrases to choose of, the model says what it takes the sound for.
    assert engine.hear(sound, None) != ""
    assert listening.engine_folder().joinpath("libvosk.dll").is_file()


@pytest.mark.skipif(
    sys.platform != "win32" or not MODEL_HERE.is_dir() or not SPOKEN.is_dir(),
    reason="needs the model and the spoken commands of the stand, which are not in the repository",
)
def test_a_command_spoken_into_the_microphone_presses_the_key_of_its_button(state, tmp_path):
    """All of it but the microphone and the key themselves: the real engine
    hears a recorded command while the key is "held", and the hub presses."""
    panel = tmp_path / "panels" / "demo" / "panel.json"
    data = json.loads(panel.read_text(encoding="utf-8"))
    data["buttons"] = [
        {"id": "gear", "label": "Gear", "keys": "KeyN", "voice": "[выпустить;]шасси"},
        {"id": "map", "label": "Карта", "keys": "KeyM"},
        {"id": "lights", "label": "Свет", "keys": "KeyL"},
    ]
    panel.write_text(json.dumps(data | {"format": 5, "window": "X4.exe"}), encoding="utf-8")
    state.store.load()
    state.hub.foreground = lambda: ForegroundInfo(1, r"C:\Games\X4.exe", "", False)
    with wave.open(str(sorted(SPOKEN.glob("landing-gear-*.wav"))[0])) as file:
        sound = file.readframes(file.getnframes())
    key = {"down": False}

    @contextlib.contextmanager
    def microphone(name, take):
        """Plays the command while the key is held, and silence otherwise."""
        done, at = threading.Event(), 0

        def pump():
            nonlocal at
            while not done.wait(0.001):
                block = sound[at : at + BLOCK * 2] if key["down"] else b""
                at += len(block)
                take(block.ljust(BLOCK * 2, b"\x00"))

        thread = threading.Thread(target=pump, daemon=True)
        thread.start()
        try:
            yield
        finally:
            done.set()
            thread.join()

    user = settings(voice=True)
    voice = Voice(
        MODEL_HERE.parent,
        lambda: user,
        state.voice._commands,  # noqa: SLF001
        state.voice._press,  # noqa: SLF001
        microphone=microphone,
        key=lambda name: key["down"],
    )

    async def said():
        state.loop = asyncio.get_running_loop()
        await asyncio.to_thread(voice.apply)
        while voice.state != "ready":
            await asyncio.sleep(0.02)
        key["down"] = True
        await asyncio.sleep(0.6)
        key["down"] = False
        while voice.last is None:
            await asyncio.sleep(0.02)
        await asyncio.sleep(0.1)  # the key of the game goes up again
        await asyncio.to_thread(voice.stop)
        state.loop = None

    asyncio.run(said())
    assert voice.last["text"] == "шасси" and voice.last["button"] == ("demo", "gear")
    assert voice.last["reason"] is None and "KeyN" in str(state.backend.trace())
    assert state.hub.recent[0]["voice"] and state.hub.recent[0]["button"] == "Gear"


def test_a_key_the_program_holds_itself_is_not_the_user_talking(state, monkeypatch):
    monkeypatch.setattr("game_remote.state.key_down", lambda name: True)
    talking = state.voice._key
    assert talking("rctrl") and talking("mouse4")
    emote = Combo(("ControlRight", "F9"))
    state.controller.hold("phone", emote)  # a button of the panel holds the right Ctrl
    assert not talking("rctrl") and talking("ralt") and talking("mouse4")
    state.controller.unhold("phone", emote)
    assert talking("rctrl") and not state.controller.is_down(None)
    # Every key of the keyboard that can be the one to talk by is known by the
    # name the program presses it by: Pause too, since the program presses it.
    keyboard = {name for name in listening.KEYS if not name.startswith("mouse")}
    assert keyboard == set(listening.PRESSED_AS)
    assert set(listening.PRESSED_AS.values()) <= set(SCAN_CODES)
    state.controller.hold("phone", Combo(("Pause",)))
    assert not talking("pause") and talking("rctrl")


def test_a_microphone_that_was_not_ready_is_tried_again(monkeypatch):
    monkeypatch.setattr(listening, "LOOK_FOR_MICROPHONES", 0.02)
    monkeypatch.setattr(listening, "TRY_AGAIN", 0.05)
    tried, states = [], []

    @contextlib.contextmanager
    def microphone(take):
        tried.append(1)
        if len(tried) < 3:
            raise OSError("not ready")
        yield

    # The microphones that are there stay the same all the while.
    thread = listener(FakeEngine(), [], {"down": False}, [], states, [], microphone)
    thread.start()
    try:
        wait_for(lambda: states == ["no_microphone", "no_microphone", "ready"])
    finally:
        thread.stop()
        thread.join(2)
    assert len(tried) == 3 and not thread.is_alive()


def test_the_sound_library_is_started_anew_even_when_it_was_not_running(monkeypatch):
    done = []

    class NotRunning(Exception):
        pass

    def terminate():
        done.append("stop")
        raise NotRunning("PortAudio not initialized")

    @contextlib.contextmanager
    def stream(**how):
        done.append(("open", how["device"]))
        yield

    fake = SimpleNamespace(
        PortAudioError=NotRunning,
        _terminate=terminate,
        _initialize=lambda: done.append("start"),
        RawInputStream=stream,
    )
    monkeypatch.setitem(sys.modules, "sounddevice", fake)
    with listening.open_microphone(None, print):
        pass
    assert done == ["stop", "start", ("open", None)]
