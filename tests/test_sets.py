"""The catalogue of sets and the tool that checks and packs it."""

import importlib.util
import io
import json
import zipfile
from pathlib import Path

import pytest

from game_remote.panels import PanelStore

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("build_sets", ROOT / "tools" / "build_sets.py")
build_sets = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build_sets)

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
ELITE = {
    "name": "Elite",
    "language": "en",
    "cover": "cover.png",
    "buttons": [{"id": "gear", "label": "Gear", "keys": "KeyN"}],
}


def write_set(root, name="elite", panel=ELITE, **files):
    folder = root / name
    folder.mkdir(parents=True)
    (folder / "panel.json").write_text(json.dumps(panel), encoding="utf-8")
    for file_name, content in {"cover.png": PNG, **files}.items():
        text = content if isinstance(content, bytes) else json.dumps(content).encode("utf-8")
        (folder / file_name.replace("_", ".")).write_bytes(text)
    return folder


def test_every_set_of_the_catalogue_can_be_imported(capsys):
    assert build_sets.main([]) == 0, capsys.readouterr().out
    # The set inside the program is a part of the catalogue.
    assert "ok   star-citizen" in capsys.readouterr().out


def test_a_set_is_packed_into_a_zip_the_program_imports(tmp_path):
    russian = {"name": "Элита", "labels": {"gear": "Шасси"}}
    notes = b"The cover is my own drawing."
    folder = write_set(tmp_path / "sets", panel_ru_json=russian, README_md=notes)
    assert build_sets.main([str(tmp_path / "out")], sources=(tmp_path / "sets",)) == 0

    data = (tmp_path / "out" / "elite.zip").read_bytes()
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        # The notes of the author stay in the catalogue; a user gets the set alone.
        assert archive.namelist() == ["cover.png", "panel.json", "panel.ru.json"]
    assert build_sets.build(folder)[0] == data  # the same set gives the same zip
    # The list of the sets is the text of the page they are downloaded from.
    listed = (tmp_path / "out" / "sets.md").read_text(encoding="utf-8")
    assert listed.splitlines()[-1] == "- **Elite** — `elite.zip` — en, ru"

    store = PanelStore(tmp_path / "panels")
    store.root.mkdir()
    assert store.import_set(data, "ru") == "elite"
    assert store.panels["elite"].panel.buttons[0].label == "Шасси"


def test_the_page_says_which_version_a_set_with_toggles_needs(tmp_path):
    """A version before toggles answers such a set with an error nobody understands."""
    buttons = [{"id": "gear", "label": "Gear", "keys": "KeyN", "type": "toggle"}]
    write_set(tmp_path / "sets", panel={**ELITE, "buttons": buttons})
    assert build_sets.main([str(tmp_path / "out")], sources=(tmp_path / "sets",)) == 0
    listed = (tmp_path / "out" / "sets.md").read_text(encoding="utf-8")
    assert listed.splitlines()[-1].endswith("needs Game Remote 0.6.0 or newer")
    assert build_sets.main(["--help"]) == 2  # and an option is not taken for a folder


def test_a_set_with_macros_names_the_window_they_press_keys_in(tmp_path, capsys):
    macro = {"id": "dock", "type": "macro", "steps": [{"keys": "KeyN"}, {"keys": "Enter"}]}
    write_set(tmp_path / "sets", panel={**ELITE, "format": 2, "buttons": [macro]})
    assert build_sets.main([str(tmp_path / "out")], sources=(tmp_path / "sets",)) == 1
    assert 'FAIL elite: panel.json: a set with macros says the "window"' in capsys.readouterr().out
    write_set(
        tmp_path / "bound", panel={**ELITE, "format": 2, "window": "E.exe", "buttons": [macro]}
    )
    assert build_sets.main([str(tmp_path / "out")], sources=(tmp_path / "bound",)) == 0
    listed = (tmp_path / "out" / "sets.md").read_text(encoding="utf-8")
    assert listed.splitlines()[-1].endswith("needs Game Remote 0.8.0 or newer")
    # The program writes format 2 into every set it exports: such a set needs
    # that version without a macro in it, too.
    write_set(tmp_path / "exported", panel={**ELITE, "format": 2})
    assert build_sets.main([str(tmp_path / "out")], sources=(tmp_path / "exported",)) == 0
    listed = (tmp_path / "out" / "sets.md").read_text(encoding="utf-8")
    assert listed.splitlines()[-1].endswith("needs Game Remote 0.8.0 or newer")


def test_the_page_says_which_version_a_set_with_signs_needs(tmp_path):
    signs = [{"id": "gear", "label": "Gear", "keys": "KeyN", "sign": "sc-landing-gear"}]
    write_set(tmp_path / "signs", panel={**ELITE, "format": 3, "buttons": signs})
    assert build_sets.main([str(tmp_path / "out")], sources=(tmp_path / "signs",)) == 0
    listed = (tmp_path / "out" / "sets.md").read_text(encoding="utf-8")
    assert listed.splitlines()[-1].endswith("needs Game Remote 0.11.0 or newer")
    # And one the program of that format exported, with nothing of the new in it.
    write_set(tmp_path / "exported", panel={**ELITE, "format": 3})
    assert build_sets.main([str(tmp_path / "out")], sources=(tmp_path / "exported",)) == 0
    listed = (tmp_path / "out" / "sets.md").read_text(encoding="utf-8")
    assert listed.splitlines()[-1].endswith("needs Game Remote 0.11.0 or newer")
    # A button of more than one cell came after that.
    large = [{"id": "fire", "label": "Fire", "keys": "Space", "width": 2}]
    write_set(tmp_path / "large", panel={**ELITE, "format": 4, "buttons": large})
    assert build_sets.main([str(tmp_path / "out")], sources=(tmp_path / "large",)) == 0
    listed = (tmp_path / "out" / "sets.md").read_text(encoding="utf-8")
    assert listed.splitlines()[-1].endswith("needs Game Remote 0.12.0 or newer")
    # And the voice after that.
    said = [{"id": "fire", "label": "Fire", "keys": "Space", "voice": "fire;open fire"}]
    write_set(tmp_path / "voice", panel={**ELITE, "format": 5, "buttons": said})
    assert build_sets.main([str(tmp_path / "out")], sources=(tmp_path / "voice",)) == 0
    listed = (tmp_path / "out" / "sets.md").read_text(encoding="utf-8")
    assert listed.splitlines()[-1].endswith("needs Game Remote 0.13.0 or newer")
    # And the commands that tell a toggle what to be after that.
    told = [{"id": "gear", "keys": "KeyN", "type": "toggle", "voice_on": "lower gear"}]
    write_set(tmp_path / "told", panel={**ELITE, "format": 6, "buttons": told})
    assert build_sets.main([str(tmp_path / "out")], sources=(tmp_path / "told",)) == 0
    listed = (tmp_path / "out" / "sets.md").read_text(encoding="utf-8")
    assert listed.splitlines()[-1].endswith("needs Game Remote 0.14.0 or newer")
    # And the Pause key after that.
    paused = [{"id": "pause", "keys": "Pause"}]
    write_set(tmp_path / "paused", panel={**ELITE, "format": 7, "buttons": paused})
    assert build_sets.main([str(tmp_path / "out")], sources=(tmp_path / "paused",)) == 0
    listed = (tmp_path / "out" / "sets.md").read_text(encoding="utf-8")
    assert listed.splitlines()[-1].endswith("needs Game Remote 0.15.0 or newer")
    # And the description of a set after that.
    write_set(tmp_path / "about", panel={**ELITE, "format": 8, "about": "Flight and combat."})
    assert build_sets.main([str(tmp_path / "out")], sources=(tmp_path / "about",)) == 0
    listed = (tmp_path / "out" / "sets.md").read_text(encoding="utf-8")
    assert listed.splitlines()[-1].endswith("needs Game Remote 0.16.0 or newer")


@pytest.mark.parametrize(
    ("name", "panel", "files", "problem"),
    [
        ("Elite", ELITE, {}, "name the folder with small Latin letters"),
        ("elite_2", ELITE, {}, "name the folder with small Latin letters"),
        ("elite", ELITE | {"language": None}, {}, "say the language of the texts"),
        ("elite", ELITE, {"spare.png": PNG}, "spare.png: the set does not use this file"),
        ("elite", ELITE, {"notes.txt": b"hello"}, "notes.txt: the set does not use this file"),
        ("elite", ELITE, {"cover.png": b"MZ not a picture"}, "cover.png: not a PNG"),
        ("elite", ELITE, {"panel_ru_json": {"labels": {"map": "Карта"}}}, "no button 'map'"),
        ("elite", ELITE | {"buttons": [{"id": "a", "keys": "Nope"}]}, {}, "panel.json: buttons"),
    ],
)
def test_a_set_with_a_mistake_fails_the_check(tmp_path, capsys, name, panel, files, problem):
    panel = {key: value for key, value in panel.items() if value is not None}
    write_set(tmp_path / "sets", name, panel, **files)
    write_set(tmp_path / "sets", "good")
    assert build_sets.main([str(tmp_path / "out")], sources=(tmp_path / "sets",)) == 1
    said = capsys.readouterr().out
    assert f"FAIL {name}: " in said and problem in said, said
    # The other sets are still checked and packed; the wrong one is not offered.
    assert sorted(path.name for path in (tmp_path / "out").iterdir()) == ["good.zip", "sets.md"]
    assert "good.zip" in (tmp_path / "out" / "sets.md").read_text(encoding="utf-8")


def test_two_sets_cannot_share_a_name(tmp_path, capsys):
    write_set(tmp_path / "sets")
    write_set(tmp_path / "samples")
    assert build_sets.main([], sources=(tmp_path / "sets", tmp_path / "samples")) == 1
    assert "FAIL elite: two sets have this name" in capsys.readouterr().out
