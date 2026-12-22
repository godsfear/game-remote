import hashlib
import io
import json
import sys
import zipfile

import pytest
from pydantic import ValidationError

from game_remote.config import Settings
from game_remote.input.keys import SCAN_CODES
from game_remote.panels import (
    FORMAT,
    NEW_KEYS,
    SAMPLE_ID,
    Button,
    HasMacros,
    LoadedPanel,
    NewerFormat,
    Panel,
    PanelStore,
    Translation,
    demo_panel,
    pack_set,
    panel_text,
    read_set,
    sign_names,
    unpack_set,
)
from game_remote.state import build_state
from game_remote.voice import advice, spoken, wanted
from game_remote.web import sample_dir


def write_panel(root, panel_id, data):
    folder = root / panel_id
    folder.mkdir(parents=True, exist_ok=True)
    text = data if isinstance(data, str) else json.dumps(data)
    (folder / "panel.json").write_text(text, encoding="utf-8")
    return folder


MINIMAL = {"name": "X4", "buttons": [{"id": "map", "label": "Map", "keys": "KeyM"}]}
# The signs of format 3: how many, and a print of their names.
SIGNS = (307, "d8ec1308ceff")


def started(data_dir):
    """What the program has in its data folder after a start."""
    settings = Settings(data_dir=data_dir, editor_port=8730, remote_port=8731, open_browser=False)
    state = build_state(settings, fake_input=True)
    state.devices.close()
    return state


def test_upgrading_uses_one_existing_set_and_keeps_it_across_restarts(tmp_path):
    root = tmp_path / "panels"
    write_panel(root, "z", MINIMAL | {"window": "X4.exe"})
    write_panel(root, "b", MINIMAL | {"window": "X4.EXE"})
    assert started(tmp_path).store.active("b")
    write_panel(root, "a", MINIMAL | {"window": "x4.exe"})
    state = started(tmp_path)
    assert state.store.alternatives() == {"a": "b", "b": "b", "z": "b"}
    state.store.delete("b")
    assert state.store.alternatives() == {"a": "a", "z": "a"}


def test_first_start_installs_the_ready_made_panel_with_its_pictures(tmp_path):
    state = started(tmp_path)
    assert list(state.store.panels) == [SAMPLE_ID]
    assert state.store.errors == {}
    loaded = state.store.panels[SAMPLE_ID]
    assert loaded.panel.name == "Star Citizen"
    assert [(b.id, b.keys, b.type) for b in loaded.panel.buttons if b.screen == 0] == [
        ("flight-ready", "AltRight+KeyR", "tap"),
        ("atc", "AltLeft+KeyN", "tap"),
        ("landing-gear", "KeyN", "toggle"),
        ("headlights", "KeyL", "toggle"),
        ("vtol", "KeyK", "toggle"),
        ("starmap", "F2", "tap"),
    ]
    # Not tied to the game's window, so the first check in Notepad works.
    assert loaded.panel.window is None
    # Three screens show how buttons are grouped: six on each.
    assert [[b.screen for b in loaded.panel.buttons].count(n) for n in range(3)] == [6, 6, 6]
    assert len(loaded.panel.screens) == 3
    # The keys the game wants held down are held for as long as the finger is.
    assert [b.id for b in loaded.panel.buttons if b.type == "hold"] == ["master-mode", "radar-ping"]
    # What the game switches on and off is a toggle; a ship starts with its gear
    # down and coupled, so those two are lit at first.
    toggles = {b.id: b.on for b in loaded.panel.buttons if b.type == "toggle"}
    assert toggles == {
        "landing-gear": True,
        "headlights": False,
        "vtol": False,
        "cruise-control": False,
        "coupled": True,
    }
    # Three pictures for the whole panel: the buttons share one tile, and each
    # has a sign of the set's own group in the library.
    pictures = [loaded.panel.cover, loaded.panel.background, loaded.panel.tile]
    assert loaded.panel.images() == set(pictures) and len(set(pictures)) == 3
    for name in pictures:
        assert loaded.image_path(name).read_bytes()[:2] == b"\xff\xd8", name
    assert [b.sign for b in loaded.panel.buttons] == [f"sc-{b.id}" for b in loaded.panel.buttons]
    assert not any(b.image for b in loaded.panel.buttons)
    public = loaded.public()
    assert public["shape"] == "square"
    assert public["background"].split("?")[0] == f"/panel-files/{SAMPLE_ID}/background.jpg"
    assert public["tile"].split("?")[0] == f"/panel-files/{SAMPLE_ID}/tile.jpg"
    assert (public["sign_color"], public["sign_glow"]) == ("#e2fdfe", "#46d7ff")
    assert public["buttons"][0]["sign"] == "/shared/signs/sc-flight-ready.svg"
    assert sorted(p.name for p in (tmp_path / "panels").iterdir()) == [SAMPLE_ID]


def test_every_packaged_picture_belongs_to_the_ready_made_panel():
    used = read_set(sample_dir(SAMPLE_ID)).panel.images()
    texts = {"panel.json", "panel.ru.json"}
    assert {p.name for p in sample_dir(SAMPLE_ID).iterdir()} == used | texts


def test_a_deleted_ready_made_panel_does_not_come_back(tmp_path):
    state = started(tmp_path)
    assert state.store.delete(SAMPLE_ID)
    assert list(started(tmp_path).store.panels) == []


def test_the_ready_made_panel_appears_next_to_the_users_panels_once(tmp_path):
    write_panel(tmp_path / "panels", "x4", MINIMAL)
    assert list(started(tmp_path).store.panels) == [SAMPLE_ID, "x4"]


def test_an_edited_ready_made_panel_is_left_alone(tmp_path):
    started(tmp_path)
    folder = write_panel(tmp_path / "panels", SAMPLE_ID, MINIMAL)
    (tmp_path / "settings.json").unlink()  # as if the mark that it was installed got lost
    assert started(tmp_path).store.panels[SAMPLE_ID].panel.name == "X4"
    assert json.loads((folder / "panel.json").read_text(encoding="utf-8")) == MINIMAL


@pytest.mark.parametrize("russian", [True, False])
def test_untouched_demo_of_the_earlier_version_gives_way(tmp_path, russian):
    old = demo_panel(russian).model_dump(exclude_none=True)
    write_panel(tmp_path / "panels", "demo", old)
    assert list(started(tmp_path).store.panels) == [SAMPLE_ID]
    # Nothing is deleted for good: the folder lies in the trash.
    (kept,) = (tmp_path / "trash").iterdir()
    assert json.loads((kept / "panel.json").read_text(encoding="utf-8")) == old


def test_demo_as_the_earlier_version_wrote_it_is_recognised(tmp_path):
    # Version 0.1.0 before this change wrote the file exactly like this.
    text = json.dumps(demo_panel(True).model_dump(exclude_none=True), ensure_ascii=False, indent=2)
    write_panel(tmp_path / "panels", "demo", text + "\n")
    assert list(started(tmp_path).store.panels) == [SAMPLE_ID]


@pytest.mark.parametrize("change", ["renamed", "picture"])
def test_an_edited_demo_stays(tmp_path, change):
    old = demo_panel(russian=False).model_dump(exclude_none=True)
    if change == "renamed":
        old["name"] = "My game"
    folder = write_panel(tmp_path / "panels", "demo", old)
    if change == "picture":
        (folder / "img-1.png").write_bytes(b"\x89PNG")
    assert list(started(tmp_path).store.panels) == ["demo", SAMPLE_ID]
    assert not (tmp_path / "trash").exists() or not list((tmp_path / "trash").iterdir())


@pytest.mark.parametrize("russian", [True, False])
def test_packaged_panels_are_valid_in_both_languages(russian):
    sample = read_set(sample_dir(SAMPLE_ID)).in_language("ru" if russian else "en")
    assert sample.language is None
    for panel in (demo_panel(russian), sample):
        assert Panel.model_validate(panel.model_dump()) == panel


def test_the_sample_is_pressed_by_voice_in_russian_and_answers_in_both_languages():
    packed = read_set(sample_dir(SAMPLE_ID))
    russian, english = packed.in_language("ru"), packed.in_language("en")
    assert (russian.format, english.format) == (8, 8)
    # Every button has a Russian command of its own, and none is like another's.
    assert all(button.voice for button in russian.buttons) and advice(russian) == {}
    said = {button.id: spoken(button) for button in russian.buttons}
    # "шасси" switches the gear; the other two tell it what to be.
    assert said["landing-gear"] == ["шасси", "выпустить шасси", "убрать шасси"]
    gear = russian.button("landing-gear")
    assert [wanted(gear, phrase) for phrase in said["landing-gear"]] == [None, True, False]
    assert said["flight-ready"] == ["готовность к полёту", "готовность"]
    # The engine hears Russian only, for now: the English buttons keep their
    # labels for a command, and have answers for the day it hears English.
    assert not any(button.voice for button in english.buttons)
    for panel, gear_down, gear_up in (
        (russian, "Шасси выпущены", "Шасси убраны"),
        (english, "Gear down", "Gear up"),
    ):
        gear = panel.button("landing-gear")
        assert (gear.reply, gear.reply_off) == (gear_down, gear_up)
        toggles = [button for button in panel.buttons if button.type == "toggle"]
        assert len(toggles) == 5 and all(button.reply and button.reply_off for button in toggles)
        assert not any(button.reply_off for button in panel.buttons if button.type != "toggle")
    # The sample stays without a window: its first check is made in Notepad.
    assert russian.window is None


def test_background_and_shape_are_checked():
    assert Panel.model_validate(MINIMAL).shape == "fill"
    assert Panel.model_validate(MINIMAL | {"shape": "square", "background": "img-1.webp"})
    for bad in ({"shape": "round"}, {"background": "../secret.png"}, {"background": "panel.json"}):
        with pytest.raises(ValidationError):
            Panel.model_validate(MINIMAL | bad)


def test_the_phone_is_told_the_keys_in_words_and_never_their_codes(tmp_path):
    write_panel(tmp_path, "x4", MINIMAL)
    store = PanelStore(tmp_path)
    store.load()
    public = store.public()
    assert public[0]["id"] == "x4" and public[0]["columns"] == 3
    assert public[0]["buttons"] == [
        {
            "id": "map",
            "label": "Map",
            "type": "tap",
            "on": False,
            "color": None,
            "image": None,
            "sign": None,
            "screen": 0,
            "width": 1,
            "height": 1,
            "keys_label": "M",
        }
    ]
    # The phone is told how a person reads the keys, never their codes.
    assert "KeyM" not in json.dumps(public)


def test_the_file_says_that_a_toggle_starts_on_only_when_it_does():
    buttons = [
        {"id": "gear", "keys": "KeyN", "type": "toggle", "on": True},
        {"id": "lights", "keys": "KeyL", "type": "toggle"},
        {"id": "map", "keys": "KeyM"},
    ]
    written = json.loads(panel_text(Panel.model_validate({"name": "x", "buttons": buttons})))
    # A file without toggles that start on is one the versions before toggles read.
    assert [button.get("on") for button in written["buttons"]] == [True, None, None]
    assert Panel.model_validate(written).buttons[0].on is True


def test_buttons_are_grouped_into_screens(tmp_path):
    # A panel without screens is one screen: files of earlier versions stay valid.
    plain = Panel.model_validate(MINIMAL)
    assert plain.screens == [] and plain.buttons[0].screen == 0

    data = {
        "name": "SC",
        "screens": ["Flight", "Combat"],
        "buttons": [
            {"id": "gear", "keys": "KeyN"},
            {"id": "missile", "keys": "KeyG", "screen": 1},
        ],
    }
    write_panel(tmp_path, "sc", data)
    store = PanelStore(tmp_path)
    store.load()
    public = store.public()[0]
    assert public["screens"] == ["Flight", "Combat"]
    assert [button["screen"] for button in public["buttons"]] == [0, 1]

    # Only a panel that has screens carries their fields in its file, so the
    # version before screens still reads what this one writes.
    store.save("sc", store.get("sc").panel)
    store.save("x4", plain)
    assert '"screen": 1' in (tmp_path / "sc" / "panel.json").read_text(encoding="utf-8")
    assert "screen" not in (tmp_path / "x4" / "panel.json").read_text(encoding="utf-8")

    for bad in (
        {"screens": ["Flight"]},  # the second button is on a screen that is not there
        {"screens": []},
        {"screens": ["Flight", ""]},
        {"screens": [f"s{n}" for n in range(9)]},
    ):
        with pytest.raises(ValidationError):
            Panel.model_validate(data | bad)


def test_keys_are_normalised_modifiers_first():
    button = Button(id="radio", keys="KeyR+ControlLeft")
    assert button.keys == "ControlLeft+KeyR"
    assert button.combo.keys == ("ControlLeft", "KeyR")


@pytest.mark.parametrize(
    "data",
    [
        {"name": "x", "buttons": [{"id": "a", "keys": "NoSuchKey"}]},
        {"name": "x", "buttons": [{"id": "a", "keys": ""}]},
        {"name": "x", "buttons": [{"id": "a", "keys": "KeyA"}, {"id": "a", "keys": "KeyB"}]},
        {"name": "x", "buttons": [{"id": "a b", "keys": "KeyA"}]},
        {"name": "x", "buttons": [{"id": "a", "keys": "KeyA", "type": "macro"}]},
        {"name": "x", "buttons": [{"id": "a", "keys": "KeyA", "type": "toggle", "on": "maybe"}]},
        {"name": "x", "buttons": [{"id": "a", "keys": "KeyA", "on": True}]},
        {"name": "x", "buttons": [{"id": "a", "keys": "KeyA", "image": "../secret.png"}]},
        {"name": "x", "buttons": [{"id": "a", "keys": "KeyA", "color": "red"}]},
        {"name": "x", "buttons": [], "columns": 0},
        {"name": "x", "buttons": [], "macro": "anything"},
        {"name": "x", "buttons": [], "format": FORMAT + 1},
        {"name": "x", "format": 5, "buttons": [{"id": "a", "keys": "KeyA", "voice": "[шасси"}]},
        {"name": "x", "format": 5, "buttons": [{"id": "a", "keys": "KeyA", "voice": "↔"}]},
        {"name": "x", "format": 5, "buttons": [{"id": "a", "keys": "KeyA", "reply_off": "Нет"}]},
        {"name": "x", "format": 6, "buttons": [{"id": "a", "keys": "KeyA", "voice_on": "свет"}]},
        {"name": "x", "format": 6, "buttons": [{"id": "a", "keys": "KeyA", "voice_off": "тьма"}]},
        {
            "name": "x",
            "format": 6,
            "buttons": [{"id": "a", "keys": "KeyA", "type": "toggle", "voice_on": "[свет"}],
        },
        {"name": "x", "format": 4, "buttons": [{"id": "a", "keys": "KeyA", "width": 0}]},
        {"name": "x", "format": 4, "buttons": [{"id": "a", "keys": "KeyA", "height": 5}]},
        # A sign: of the library or a picture with a clear background, and nothing else.
        {"name": "x", "buttons": [{"id": "a", "keys": "KeyA", "sign": "no-such-sign"}]},
        {"name": "x", "buttons": [{"id": "a", "keys": "KeyA", "sign": "gear.jpg"}]},
        {"name": "x", "buttons": [{"id": "a", "keys": "KeyA", "sign": "../gear.png"}]},
        {"name": "x", "buttons": [{"id": "a", "keys": "KeyA", "sign": "gear.svg"}]},
        {"name": "x", "buttons": [{"id": "a", "keys": "KeyA", "sign": ""}]},
        {"name": "x", "buttons": [], "tile": "../tile.png"},
        {"name": "x", "buttons": [], "sign_color": "cyan"},
        {"name": "x", "buttons": [], "sign_glow": "#12345"},
        # A macro: steps and nothing else to press, not too many and not too long.
        {"name": "x", "buttons": [{"id": "a", "type": "macro"}]},
        {"name": "x", "buttons": [{"id": "a", "type": "macro", "steps": []}]},
        {"name": "x", "buttons": [{"id": "a", "type": "macro", "steps": [{"keys": "Nope"}]}]},
        {"name": "x", "buttons": [{"id": "a", "type": "macro", "steps": [{"wait": 100}]}]},
        {"name": "x", "buttons": [{"id": "a", "type": "macro", "steps": [{"keys": "KeyA"}] * 21}]},
        {
            "name": "x",
            "buttons": [
                {"id": "a", "type": "macro", "steps": [{"keys": "KeyA", "wait": 5000}] * 7}
            ],
        },
        {
            "name": "x",
            "buttons": [{"id": "a", "type": "macro", "steps": [{"keys": "KeyA", "hold": 5001}]}],
        },
        {
            "name": "x",
            "buttons": [{"id": "a", "type": "macro", "steps": [{"keys": "KeyA", "text": "hi"}]}],
        },
        {"name": "x", "buttons": [{"id": "a", "keys": "KeyA", "steps": [{"keys": "KeyB"}]}]},
        {"name": "x", "buttons": [{"id": "a"}]},
        {"buttons": []},
    ],
)
def test_invalid_panels_are_rejected(data):
    with pytest.raises(ValidationError):
        Panel.model_validate(data)


def test_a_broken_file_does_not_hide_the_other_panels(tmp_path):
    write_panel(tmp_path, "good", MINIMAL)
    write_panel(tmp_path, "broken", "{ not json")
    write_panel(tmp_path, "wrong", {"name": "x", "buttons": [{"id": "a", "keys": "Nope"}]})
    write_panel(tmp_path, "bad name", MINIMAL)
    store = PanelStore(tmp_path)
    store.load()
    assert list(store.panels) == ["good"]
    assert set(store.errors) == {"broken", "wrong", "bad name"}
    assert "buttons.0.keys" in store.errors["wrong"]


def test_file_with_a_byte_order_mark_loads(tmp_path):
    # Notepad on Windows may save UTF-8 with a BOM.
    folder = tmp_path / "x4"
    folder.mkdir()
    (folder / "panel.json").write_bytes(b"\xef\xbb\xbf" + json.dumps(MINIMAL).encode())
    store = PanelStore(tmp_path)
    store.load()
    assert "x4" in store.panels


def test_reload_only_when_files_change(tmp_path):
    folder = write_panel(tmp_path, "x4", MINIMAL)
    store = PanelStore(tmp_path)
    store.load()
    assert not store.reload_if_changed()

    changed = dict(MINIMAL, name="X4: Foundations")
    (folder / "panel.json").write_text(json.dumps(changed), encoding="utf-8")
    assert store.reload_if_changed()
    assert store.panels["x4"].panel.name == "X4: Foundations"

    write_panel(tmp_path, "second", MINIMAL)
    assert store.reload_if_changed()
    assert set(store.panels) == {"x4", "second"}

    (folder / "panel.json").unlink()
    assert store.reload_if_changed()
    assert set(store.panels) == {"second"}


def test_only_images_used_by_a_button_are_served(tmp_path):
    data = {"name": "x", "buttons": [{"id": "a", "keys": "KeyA", "image": "map.png"}]}
    folder = write_panel(tmp_path, "x4", data)
    (folder / "map.png").write_bytes(b"png")
    (folder / "other.png").write_bytes(b"png")
    store = PanelStore(tmp_path)
    store.load()
    loaded = store.panels["x4"]
    assert loaded.image_path("map.png") == folder / "map.png"
    assert loaded.image_path("other.png") is None
    assert loaded.image_path("panel.json") is None
    assert loaded.public()["buttons"][0]["image"].split("?")[0] == "/panel-files/x4/map.png"


@pytest.mark.skipif(sys.platform == "win32", reason="Windows asks the system, not the environment")
@pytest.mark.parametrize(
    ("lang", "label"), [("ru_RU.UTF-8", "Шасси"), ("de_DE.UTF-8", "Landing gear")]
)
def test_ready_made_panel_follows_the_system_language(tmp_path, monkeypatch, lang, label):
    monkeypatch.delenv("LC_ALL", raising=False)
    monkeypatch.delenv("LC_MESSAGES", raising=False)
    monkeypatch.setenv("LANG", lang)
    store = PanelStore(tmp_path)
    assert store.install_sample()
    assert not store.install_sample()
    store.load()
    assert store.panels[SAMPLE_ID].panel.buttons[2].label == label


SET = {
    "name": "Elite",
    "language": "de",
    "cover": "cover.png",
    "screens": ["Flug", "Kampf"],
    "buttons": [
        {"id": "gear", "label": "Fahrwerk", "keys": "KeyN"},
        {"id": "fire", "label": "Feuer", "keys": "KeyG", "screen": 1},
    ],
}
RUSSIAN = {"name": "Элита", "screens": ["Полёт", "Бой"], "labels": {"gear": "Шасси"}}


def write_set(root, panel=SET, **translations):
    folder = write_panel(root, "elite", panel)
    (folder / "cover.png").write_bytes(b"\x89PNG\r\n\x1a\n")
    for language, texts in translations.items():
        (folder / f"panel.{language}.json").write_text(json.dumps(texts), encoding="utf-8")
    return folder


def test_a_set_becomes_a_panel_in_one_language(tmp_path):
    shared = read_set(write_set(tmp_path / "shared", ru=RUSSIAN, en={"labels": {"gear": "Gear"}}))

    def labels(panel):
        return [button.label for button in panel.buttons]

    # The user's language if the set has it. A button without a translation
    # keeps the label of the author.
    russian = shared.in_language("ru")
    assert (russian.name, russian.screens, labels(russian)) == (
        "Элита",
        ["Полёт", "Бой"],
        ["Шасси", "Feuer"],
    )
    # The language of panel.json itself counts as one the set has.
    assert labels(shared.in_language("de")) == ["Fahrwerk", "Feuer"]
    # Else English, and without English what the author wrote.
    assert labels(shared.in_language("fr")) == ["Gear", "Feuer"]
    only_russian = read_set(write_set(tmp_path / "other", ru=RUSSIAN))
    assert labels(only_russian.in_language("fr")) == ["Fahrwerk", "Feuer"]
    # Several languages are tried in the order the user reads them.
    assert labels(shared.in_language("fr", "ru", "en")) == ["Шасси", "Feuer"]
    assert labels(shared.in_language("fr", "de", "ru")) == ["Fahrwerk", "Feuer"]
    assert labels(shared.in_language()) == ["Gear", "Feuer"]

    # In the user's folder it is a plain panel: its pictures, one language.
    store = PanelStore(tmp_path / "panels")
    store.install_set(shared, "elite", "ru")
    store.load()
    # The file carries the format of the program that wrote it.
    assert store.panels["elite"].panel == russian.model_copy(update={"format": FORMAT})
    assert russian.language is None
    assert sorted(p.name for p in (tmp_path / "panels" / "elite").iterdir()) == [
        "cover.png",
        "panel.json",
    ]


@pytest.mark.parametrize(
    ("panel", "translations", "problem"),
    [
        (SET, {"ru": RUSSIAN | {"screens": ["Полёт"]}}, "panel.ru.json: the panel has 2 screens"),
        (SET, {"ru": {"labels": {"map": "Карта"}}}, "panel.ru.json: the panel has no button 'map'"),
        (SET, {"ru": {"keys": "KeyM"}}, "panel.ru.json: keys"),
        (SET, {"de": {"name": "Elite"}}, "panel.de.json: panel.json is in this language"),
        (SET, {"rus": RUSSIAN}, "panel.rus.json: a translation is called like"),
        (SET | {"background": "space.png"}, {}, "panel.json: the picture space.png"),
        (SET | {"language": "german"}, {}, "panel.json: language"),
    ],
)
def test_a_set_with_a_mistake_names_the_file(tmp_path, panel, translations, problem):
    with pytest.raises(ValueError, match=problem):
        read_set(write_set(tmp_path, panel, **translations))


def test_a_panel_of_a_newer_version_asks_for_an_update(tmp_path, monkeypatch):
    """Not "buttons.0.type: Input should be ...": a newer program wrote the
    file, and what it wrote there this one cannot judge."""
    newer = MINIMAL | {"format": FORMAT + 1, "buttons": [{"id": "a", "type": "macro"}]}
    with pytest.raises(NewerFormat, match="^made for a newer version of Game Remote"):
        read_set(write_set(tmp_path / "shared", newer))
    # The same for a folder of the user's own: copied from a PC with a newer program.
    store = PanelStore(tmp_path / "panels")
    write_panel(store.root, "x4", newer)
    write_panel(store.root, "old", MINIMAL | {"format": 1})
    store.load()
    assert list(store.panels) == ["old"]
    assert store.errors == {"x4": "made for a newer version of Game Remote: update the program"}
    # A format that is no number is a mistake like any other, also one that
    # looks like a number: the versions before this one refuse it as well.
    with pytest.raises(ValueError, match="panel.json: format"):
        read_set(write_set(tmp_path / "wrong", MINIMAL | {"format": "1"}))
    # A file gets the number of the program that writes it, not the one the
    # panel was read with: with the next format the program before it refuses
    # what the new one saves and exports.
    monkeypatch.setattr("game_remote.panels.FORMAT", FORMAT + 1)
    written = json.loads(panel_text(Panel.model_validate(MINIMAL | {"format": 1})))
    monkeypatch.undo()
    assert written["format"] == FORMAT + 1
    with pytest.raises(NewerFormat):
        read_set(write_set(tmp_path / "next", written))
    assert json.loads(panel_text(Panel.model_validate(MINIMAL)))["format"] == FORMAT
    # The same for a panel that was read with the newest number this program knows.
    monkeypatch.setattr("game_remote.panels.FORMAT", FORMAT + 1)
    newest = panel_text(Panel.model_validate(MINIMAL | {"format": FORMAT}))
    monkeypatch.undo()
    assert json.loads(newest)["format"] == FORMAT + 1
    # A file holds only what differs from what a missing field means.
    assert json.loads(
        panel_text(Panel.model_validate(MINIMAL | {"columns": 3, "shape": "fill"}))
    ) == {
        "format": FORMAT,
        "name": "X4",
        "buttons": [{"id": "map", "label": "Map", "keys": "KeyM"}],
    }
    # What the versions before this one took, this one takes too.
    assert read_set(write_set(tmp_path / "float", MINIMAL | {"format": 1.0})).panel.name == "X4"


def picture(model) -> dict[str, str]:
    """Every field a file of this model may hold, with the limits on its value."""
    limits = (
        "const",
        "enum",
        "exclusiveMaximum",
        "maxItems",
        "maxLength",
        "maximum",
        "minLength",
        "minimum",
        "pattern",
    )
    fields: dict[str, list[str]] = {}

    def walk(node, field):
        if isinstance(node, list):
            for item in node:
                walk(item, field)
        elif isinstance(node, dict):
            for key, value in node.items():
                if key in limits:
                    fields[field].append(f"{key}={value}")
                elif key in ("properties", "$defs"):
                    for name, inner in value.items():
                        inner_field = f"{field}.{name}".lstrip(".")
                        fields[inner_field] = []
                        walk(inner, inner_field)
                else:
                    walk(value, field)

    walk(model.model_json_schema(), "")
    return {field: " ".join(sorted(found)) for field, found in fields.items()}


MACRO = {
    "id": "dock",
    "label": "Dock",
    "type": "macro",
    "steps": [{"keys": "KeyN+AltLeft", "wait": 500}, {"keys": "Enter", "hold": 200}],
}


def test_a_macro_is_a_button_with_steps(tmp_path):
    panel = Panel.model_validate(MINIMAL | {"buttons": [MACRO], "window": "X4.exe"})
    button = panel.buttons[0]
    assert [step.keys for step in button.steps] == ["AltLeft+KeyN", "Enter"]  # modifiers first
    assert (button.keys, button.duration_ms(), panel.macros()) == (None, 700, 1)
    assert button.keys_label() == "Alt+N, Enter"

    # The file has the steps and nothing a step does not need; the phone gets no keys.
    written = json.loads(panel_text(panel))
    assert written["format"] == FORMAT
    assert written["buttons"] == [
        {
            "id": "dock",
            "label": "Dock",
            "type": "macro",
            "steps": [{"keys": "AltLeft+KeyN", "wait": 500}, {"keys": "Enter", "hold": 200}],
        }
    ]
    assert "steps" not in json.loads(panel_text(Panel.model_validate(MINIMAL)))["buttons"][0]
    store = PanelStore(tmp_path / "panels")
    write_panel(store.root, "x4", written)
    store.load()
    shown = store.panels["x4"].public()["buttons"][0]
    assert shown["type"] == "macro" and "steps" not in shown and "keys" not in shown

    # A set written by hand has to say that it is of the format with macros:
    # the program before them takes silence for format 1.
    assert panel.needs_format() == 2
    for silent in ({}, {"format": 1}):
        by_hand = {key: value for key, value in written.items() if key != "format"} | silent
        with pytest.raises(ValueError, match='panel.json: a panel with a macro says "format": 2'):
            read_set(write_set(tmp_path / f"by-hand-{len(silent)}", by_hand))
    assert read_set(write_set(tmp_path / "said", written)).panel.macros() == 1


def test_a_set_with_macros_is_imported_only_when_they_are_welcome(tmp_path):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        text = panel_text(Panel.model_validate(MINIMAL | {"buttons": [MACRO], "window": "X4.exe"}))
        archive.writestr("panel.json", text)
    store = PanelStore(tmp_path / "panels")
    store.root.mkdir()
    store.load()
    with pytest.raises(HasMacros) as asked:
        store.import_set(out.getvalue(), "en", macros=False)
    assert (asked.value.count, asked.value.window) == (1, "X4.exe")
    assert list(store.root.iterdir()) == [] and not store.reload_if_changed()
    # Who says nothing about macros does not get them.
    with pytest.raises(HasMacros):
        store.import_set(out.getvalue(), "en")
    assert store.import_set(out.getvalue(), "en", macros=True) == "x4"


def test_a_change_of_the_file_is_not_made_without_a_thought_about_its_format():
    """This test fails when a file of a set may hold something new: a field, a
    kind of button, a longer label, one more column. The program before the
    change refuses such a file. So raise FORMAT in ``panels.py`` and let
    ``Panel.format`` take the new number too: then that program asks for an
    update instead of naming what it stumbled over. A set written by hand that
    uses what is new and still says the old number must be refused as well.
    After that write the new picture of the files here. (Toggles came in 0.6.0 without it, and 0.5.0
    answers them with "buttons.0.type: Input should be".)"""
    image = r"pattern=^[A-Za-z0-9_-][A-Za-z0-9_. -]{0,80}\.(png|jpg|jpeg|webp)$"
    assert FORMAT == 8
    # The keys the program presses are a part of the format too: a new one
    # goes into NEW_KEYS with a new number.
    assert len(SCAN_CODES) == 115 + len(NEW_KEYS)
    # The signs that ship with the program are a part of the format: a set
    # names them, and the program before a new sign does not have it.
    signs = "\n".join(sorted(sign_names()))
    assert (len(sign_names()), hashlib.sha256(signs.encode()).hexdigest()[:12]) == SIGNS
    assert picture(Panel) == {
        "Button": "",
        "Button.color": "pattern=^#[0-9a-fA-F]{6}$",
        "Button.height": "maximum=4 minimum=1",
        "Button.id": "pattern=^[A-Za-z0-9_-]{1,40}$",
        "Button.image": image,
        "Button.keys": "",
        "Button.label": "maxLength=40",
        "Button.on": "",
        "Button.reply": "maxLength=200",
        "Button.reply_off": "maxLength=200",
        "Button.screen": "exclusiveMaximum=8 minimum=0",
        "Button.sign": "",
        "Button.steps": "maxItems=20",
        "Button.type": "enum=['tap', 'hold', 'toggle', 'macro']",
        "Button.voice": "maxLength=120",
        "Button.voice_off": "maxLength=120",
        "Button.voice_on": "maxLength=120",
        "Button.width": "maximum=4 minimum=1",
        "Step": "",
        "Step.hold": "maximum=5000 minimum=1",
        "Step.keys": "",
        "Step.wait": "maximum=5000 minimum=0",
        "about": "maxLength=200",
        "background": image,
        "buttons": "maxItems=200",
        "columns": "maximum=8 minimum=1",
        "cover": image,
        "format": "enum=[1, 2, 3, 4, 5, 6, 7, 8]",
        "language": "pattern=^[a-z]{2}$",
        "name": "maxLength=60 minLength=1",
        "screens": "maxItems=8 maxLength=24 minLength=1",
        "shape": "enum=['fill', 'square']",
        "sign_color": "pattern=^#[0-9a-fA-F]{6}$",
        "sign_glow": "pattern=^#[0-9a-fA-F]{6}$",
        "tile": image,
        "window": "maxLength=260",
    }
    # The translations of a set travel with it and are read as strictly.
    assert picture(Translation) == {
        "about": "maxLength=200",
        "labels": "maxLength=40",
        "name": "maxLength=60 minLength=1",
        "reply": "maxLength=200",
        "reply_off": "maxLength=200",
        "screens": "maxLength=24 minLength=1",
        "voice": "maxLength=120",
        "voice_off": "maxLength=120",
        "voice_on": "maxLength=120",
    }


THEMED = MINIMAL | {
    "tile": "tile.jpg",
    "sign_color": "#dcfaff",
    "sign_glow": "#46d7ff",
    "buttons": [
        {"id": "power", "keys": "KeyP", "sign": "power"},
        {"id": "gear", "keys": "KeyN", "sign": "gear.png"},
        {"id": "map", "keys": "KeyM", "image": "map.jpg", "sign": "sc-starmap"},
        {"id": "plain", "keys": "KeyX"},
    ],
}


def test_a_button_is_put_together_of_a_tile_and_a_sign(tmp_path):
    panel = Panel.model_validate(THEMED)
    assert panel.needs_format() == 3
    # The files of the panel: a sign of the library is not one of them.
    assert panel.images() == {"tile.jpg", "gear.png", "map.jpg"}
    written = json.loads(panel_text(panel))
    assert written == {"format": FORMAT} | THEMED

    folder = write_panel(tmp_path, "x4", written)
    for name in panel.images():
        (folder / name).write_bytes(b"\x89PNG\r\n\x1a\n")
    store = PanelStore(tmp_path)
    store.load()
    loaded = store.panels["x4"]
    public = loaded.public()
    assert public["tile"].startswith("/panel-files/x4/tile.jpg?v=")
    assert (public["sign_color"], public["sign_glow"]) == ("#dcfaff", "#46d7ff")
    signs = [button["sign"] for button in public["buttons"]]
    assert signs[0] == "/shared/signs/power.svg" and signs[2] == "/shared/signs/sc-starmap.svg"
    assert signs[1].startswith("/panel-files/x4/gear.png?v=") and signs[3] is None
    # The phone is given the tile and a sign of one's own like any picture of the panel.
    assert loaded.image_path("tile.jpg") and loaded.image_path("gear.png")

    # A set carries the tile and the sign that is a file, and names the others.
    with zipfile.ZipFile(io.BytesIO(pack_set(loaded, "en"))) as archive:
        assert sorted(archive.namelist()) == ["gear.png", "map.jpg", "panel.json", "tile.jpg"]
    # What is gone from the folder is gone from the set; a sign of the library stays.
    (folder / "tile.jpg").unlink()
    (folder / "gear.png").unlink()
    with zipfile.ZipFile(io.BytesIO(pack_set(loaded, "en"))) as archive:
        shared = json.loads(archive.read("panel.json"))
    assert "tile" not in shared
    assert [b.get("sign") for b in shared["buttons"]] == ["power", None, "sc-starmap", None]


def test_the_program_reads_the_largest_set_it_writes(tmp_path):
    """Every button with a picture and a sign of its own, and all the rest."""
    buttons = [
        {"id": f"b{n}", "keys": "KeyA", "image": f"i{n}.png", "sign": f"s{n}.png"}
        for n in range(200)
    ]
    whole = {"cover": "cover.png", "background": "back.png", "tile": "tile.png"}
    folder = write_panel(tmp_path / "panels", "big", MINIMAL | whole | {"buttons": buttons})
    panel = Panel.model_validate(MINIMAL | whole | {"buttons": buttons})
    for name in panel.images():
        (folder / name).write_bytes(b"\x89PNG\r\n\x1a\n")
    (tmp_path / "back").mkdir()
    unpack_set(pack_set(LoadedPanel("big", folder, panel), "en"), tmp_path / "back")
    assert len(list((tmp_path / "back").iterdir())) == 404


@pytest.mark.parametrize(
    "new",
    [
        {"tile": "cover.png"},
        {"sign_color": "#ffffff"},
        {"sign_glow": "#ffffff"},
        {"buttons": [{"id": "a", "keys": "KeyA", "sign": "power"}]},
    ],
)
def test_a_file_with_a_sign_or_a_tile_says_its_format(tmp_path, new):
    """The program before signs takes a file that says an older number for one
    it can read, and answers with the name of the field it stumbled over."""
    for silent in ({}, {"format": 1}, {"format": 2}):
        with pytest.raises(ValueError, match='signs or a tile says "format": 3'):
            read_set(write_set(tmp_path / "old", MINIMAL | new | silent))
    assert read_set(write_set(tmp_path / "new", MINIMAL | new | {"format": 3}))


def test_a_button_takes_more_than_one_cell(tmp_path):
    wide = {"id": "fire", "keys": "Space", "width": 3}
    tall = {"id": "boost", "keys": "ShiftLeft", "height": 2}
    panel = Panel.model_validate(MINIMAL | {"buttons": [wide, tall, {"id": "map", "keys": "KeyM"}]})
    assert panel.needs_format() == 4
    # The file says the size of a button only where it is not one cell.
    written = json.loads(panel_text(panel))
    assert written["buttons"] == [wide, tall, {"id": "map", "keys": "KeyM"}]
    write_panel(tmp_path, "x4", written)
    store = PanelStore(tmp_path)
    store.load()
    shown = store.panels["x4"].public()["buttons"]
    assert [(b["width"], b["height"]) for b in shown] == [(3, 1), (1, 2), (1, 1)]

    # The program before such buttons takes a file that says an older number
    # for one it can read: a file written by hand has to say what it is.
    for size in ({"width": 2}, {"height": 2}):
        large = MINIMAL | {"buttons": [{"id": "a", "keys": "KeyA"} | size]}
        for silent in ({}, {"format": 3}):
            with pytest.raises(ValueError, match='more than one cell says "format": 4'):
                read_set(write_set(tmp_path / "old", large | silent))
        assert read_set(write_set(tmp_path / "new", large | {"format": 4}))


VOICED = MINIMAL | {
    "buttons": [
        {"id": "gear", "label": "Gear", "keys": "KeyN", "type": "toggle"}
        | {"voice": "[lower;]gear", "reply": "Gear down;Wheels down", "reply_off": "Gear up"},
        {"id": "map", "label": "Map", "keys": "KeyM", "reply": "Map"},
        {"id": "scan", "label": "Scan", "keys": "KeyV"},
    ],
}


def test_a_button_has_a_voice_command_and_answers(tmp_path):
    panel = Panel.model_validate(VOICED)
    assert panel.needs_format() == 5
    # The file holds them as they were written, and only where they are.
    written = json.loads(panel_text(panel))
    assert written == {"format": FORMAT} | VOICED
    # The phone draws the panel without them: the voice is heard on the PC.
    write_panel(tmp_path, "x4", written)
    store = PanelStore(tmp_path)
    store.load()
    shown = store.panels["x4"].public()["buttons"][0]
    assert not {"voice", "reply", "reply_off"} & set(shown)

    # A file written by hand that has any of them says its format.
    # An answer that is empty is a field the program before the voice does not know.
    for new in ({"voice": "gear"}, {"reply": "Done"}, {"reply": ""}):
        spoken = MINIMAL | {"buttons": [{"id": "a", "keys": "KeyA"} | new]}
        for silent in ({}, {"format": 4}):
            with pytest.raises(ValueError, match='voice command or a reply says "format": 5'):
                read_set(write_set(tmp_path / "old", spoken | silent))
        assert read_set(write_set(tmp_path / "new", spoken | {"format": 5}))


def test_a_set_has_a_description_in_every_language(tmp_path):
    told = MINIMAL | {"about": "Flight and combat."}
    assert Panel.model_validate(told).needs_format() == 8
    # An empty description is a field the program before it does not know.
    for new in (told, MINIMAL | {"about": ""}):
        for old in ({}, {"format": 7}):
            with pytest.raises(ValueError, match='a description says "format": 8'):
                read_set(write_set(tmp_path / "old", new | old))
    english = told | {"format": 8, "language": "en"}
    folder = write_set(tmp_path / "new", english, ru={"about": "Полёт и бой."})
    packed = read_set(folder)
    assert packed.in_language("ru").about == "Полёт и бой."
    assert packed.in_language("en").about == "Flight and combat."
    # However it was typed, a description is kept as one paragraph.
    typed = MINIMAL | {"about": "  Flight\n and  combat. "}
    assert Panel.model_validate(typed).about == "Flight and combat."
    assert Translation.model_validate({"about": "Полёт\nи бой."}).about == "Полёт и бой."
    # Without its own, a translation keeps the description the set has.
    folder = write_set(tmp_path / "plain", english, ru={"name": "Игра"})
    assert read_set(folder).in_language("ru").about == "Flight and combat."
    # A translation with a description makes the set of format 8 as well.
    older = MINIMAL | {"format": 7, "language": "en"}
    with pytest.raises(ValueError, match='panel.ru.json: .*description says "format": 8'):
        read_set(write_set(tmp_path / "older", older, ru={"about": "Полёт и бой."}))


def test_the_pause_key_came_with_its_own_format(tmp_path):
    paused = MINIMAL | {"buttons": [{"id": "a", "keys": "ShiftLeft+Pause"}]}
    step = {"id": "a", "type": "macro", "steps": [{"keys": "Pause"}]}
    for new in (paused, MINIMAL | {"buttons": [step], "window": "X4.exe"}):
        assert Panel.model_validate(new).needs_format() == 7
        # A file written by hand says so: the program before the key names
        # the key it stumbled over, and not "update me".
        for old in ({}, {"format": 6}):
            with pytest.raises(ValueError, match='the Pause key says "format": 7'):
                read_set(write_set(tmp_path / "old", new | old))
        assert read_set(write_set(tmp_path / "new", new | {"format": 7}))


def test_a_toggle_has_commands_that_turn_it_on_and_off(tmp_path):
    turned = VOICED["buttons"][0] | {"voice_on": "lower gear", "voice_off": "raise gear"}
    told = VOICED | {"buttons": [turned, *VOICED["buttons"][1:]]}
    panel = Panel.model_validate(told)
    assert panel.needs_format() == 6
    assert json.loads(panel_text(panel)) == {"format": FORMAT} | told
    # The program before them reads format 5: a file with them says its own.
    for silent in ({}, {"format": 5}):
        with pytest.raises(ValueError, match='turns on or off says "format": 6'):
            read_set(write_set(tmp_path / "old", told | silent))

    # A translation has them in its language, for toggles only.
    english = told | {"format": 6, "language": "en"}
    russian = {"voice_on": {"gear": "выпустить шасси"}, "voice_off": {"gear": "убрать шасси"}}
    gear = read_set(write_set(tmp_path / "set", english, ru=russian)).in_language("ru").buttons[0]
    assert (gear.voice, gear.voice_on, gear.voice_off) == (None, "выпустить шасси", "убрать шасси")
    with pytest.raises(ValueError, match='panel.ru.json: "voice_on" is for a button of the type'):
        read_set(write_set(tmp_path / "wrong", english, ru={"voice_on": {"map": "карта"}}))
    older = VOICED | {"format": 5, "language": "en"}
    with pytest.raises(ValueError, match='panel.ru.json: .*turn on or off says "format": 6'):
        read_set(write_set(tmp_path / "silent", older, ru=russian))


def test_a_set_has_its_voice_in_every_language(tmp_path):
    russian = {
        "labels": {"gear": "Шасси"},
        "voice": {"gear": "[выпустить;]шасси"},
        "reply": {"gear": "Шасси выпущены", "map": "Карта"},
        "reply_off": {"gear": "Шасси убраны"},
    }
    english = VOICED | {"format": 5, "language": "en"}
    shared = read_set(write_set(tmp_path / "set", english, ru=russian))
    gear, chart, scan = shared.in_language("ru").buttons
    assert (gear.label, gear.voice) == ("Шасси", "[выпустить;]шасси")
    assert (gear.reply, gear.reply_off) == ("Шасси выпущены", "Шасси убраны")
    # What a language does not have is not said in another one: the label is.
    assert (chart.label, chart.voice, chart.reply) == ("Map", None, "Карта")
    assert (scan.voice, scan.reply) == (None, None)
    assert shared.in_language("en").buttons[0].voice == "[lower;]gear"

    wrong = [
        ({"voice": {"nowhere": "шасси"}}, "the panel has no button 'nowhere'"),
        ({"voice": {"gear": "[шасси"}}, "not closed"),
        (
            {"reply_off": {"map": "Карта убрана"}},
            '"reply_off" is for a button of the type "toggle"',
        ),
    ]
    for texts, said in wrong:
        with pytest.raises(ValueError, match=f"panel.ru.json: .*{said}"):
            read_set(write_set(tmp_path / "wrong", english, ru=texts))
    # A set whose translation alone has the voice says its format all the same.
    plain = MINIMAL | {"language": "en", "buttons": [{"id": "gear", "keys": "KeyN"}]}
    with pytest.raises(
        ValueError, match='panel.ru.json: a set with voice commands says "format": 5'
    ):
        read_set(write_set(tmp_path / "silent", plain, ru={"voice": {"gear": "шасси"}}))
    assert read_set(
        write_set(tmp_path / "said", plain | {"format": 5}, ru={"voice": {"gear": "шасси"}})
    )


def test_a_set_that_cannot_be_moved_in_leaves_no_draft(tmp_path, monkeypatch):
    def refused(source, target):
        raise PermissionError(13, "Access is denied")

    shared = read_set(write_set(tmp_path / "shared"))
    store = PanelStore(tmp_path / "panels")
    store.root.mkdir()
    monkeypatch.setattr("game_remote.files.os.replace", refused)
    with pytest.raises(PermissionError):
        store.install_set(shared, "elite", "en")
    assert list(store.root.iterdir()) == []

    # A draft that a crash left behind is not taken for a game.
    write_panel(store.root, ".elite.tmp", MINIMAL)
    store.load()
    assert store.panels == {} and store.errors == {}


def test_a_zip_cannot_write_to_a_device_of_windows(tmp_path):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("panel.json", json.dumps(MINIMAL))
        for name in ("con.png", "CON .png", "aux.jpg", "Com1.webp", "lpt9  .png", "nul.json"):
            archive.writestr(name, b"\x89PNG\r\n\x1a\n")
        archive.writestr("console.png", b"\x89PNG\r\n\x1a\n")  # only looks like one
    unpack_set(out.getvalue(), tmp_path)
    assert sorted(p.name for p in tmp_path.iterdir()) == ["console.png", "panel.json"]


def test_the_watcher_leaves_an_import_alone(tmp_path, monkeypatch):
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w") as archive:
        archive.writestr("panel.json", json.dumps(MINIMAL))
    store = PanelStore(tmp_path / "panels")
    store.root.mkdir()
    store.load()
    seen = []
    install = store.install_set

    def install_and_look(*args, **options):
        install(*args, **options)
        # The folder is there and the import has not read it yet: the watcher
        # must not announce the panel a second time.
        seen.append(store.reload_if_changed())

    monkeypatch.setattr(store, "install_set", install_and_look)
    assert store.import_set(out.getvalue(), "en") == "x4"
    assert seen == [False] and list(store.panels) == ["x4"]
    assert not store.reload_if_changed()
    # A refused file does not leave the watcher switched off.
    with pytest.raises(ValueError, match="not a zip"):
        store.import_set(b"nothing", "en")
    write_panel(store.root, "second", MINIMAL)
    assert store.reload_if_changed()


def test_the_program_starts_without_a_ready_made_panel_it_cannot_read(tmp_path, monkeypatch):
    def unreadable(folder):
        raise ValueError("panel.json: Permission denied")

    monkeypatch.setattr("game_remote.panels.read_set", unreadable)
    state = started(tmp_path)
    assert state.store.panels == {}
    # Not marked as installed: the next start tries again.
    assert not (tmp_path / "settings.json").exists()


def test_a_game_named_like_a_windows_device_gets_a_usable_folder(tmp_path):
    store = PanelStore(tmp_path / "panels")
    assert store.create("CON") == "game-con"
    assert store.create("Com1") == "game-com1"
    assert store.create("Console") == "console"
