"""The catalogue of sets and the tool that checks and packs it."""

import base64
import hashlib
import importlib.util
import io
import json
import zipfile
from pathlib import Path

import pytest
from pydantic import ValidationError

from game_remote.catalogue import LIST_FORMAT, MAX_COVER_BYTES, ListedSet, SetsList
from game_remote.panels import FORMAT, PanelStore

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("build_sets", ROOT / "tools" / "build_sets.py")
build_sets = importlib.util.module_from_spec(spec)
spec.loader.exec_module(build_sets)

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
ELITE = {
    "format": 8,
    "name": "Elite",
    "about": "Flight and combat.",
    "language": "en",
    "cover": "cover.png",
    "buttons": [{"id": "gear", "label": "Gear", "keys": "KeyN"}],
}
NEEDS = "нужен Game Remote 0.16.0 или новее / needs Game Remote 0.16.0 or newer"


def write_set(root, name="elite", panel=ELITE, **files):
    folder = root / name
    folder.mkdir(parents=True)
    (folder / "panel.json").write_text(json.dumps(panel), encoding="utf-8")
    for file_name, content in {"cover.png": PNG, **files}.items():
        text = content if isinstance(content, bytes) else json.dumps(content).encode("utf-8")
        (folder / file_name.replace("_", ".")).write_bytes(text)
    return folder


def built(folder: Path) -> dict:
    """The list for the program that a build left in ``folder``."""
    return json.loads((folder / "sets.json").read_text(encoding="utf-8"))


def test_every_set_of_the_catalogue_can_be_imported(capsys):
    assert build_sets.main([]) == 0, capsys.readouterr().out
    # The set inside the program is a part of the catalogue.
    assert "ok   star-citizen" in capsys.readouterr().out
    assert build_sets.main(["--help"]) == 2  # an option is not taken for a folder


def test_every_format_a_set_can_be_of_has_its_version():
    """A set of the catalogue has a description, so it is of format 8 or newer.
    When the format grows, the lists have to say which version reads it."""
    assert set(build_sets.NEEDS) == set(range(8, FORMAT + 1))


def test_a_set_is_packed_into_a_zip_the_program_imports(tmp_path):
    russian = {"name": "Элита", "about": "Полёт и бой.", "labels": {"gear": "Шасси"}}
    notes = b"The cover is my own drawing."
    folder = write_set(tmp_path / "sets", panel_ru_json=russian, README_md=notes)
    assert build_sets.main([str(tmp_path / "out")], sources=(tmp_path / "sets",)) == 0

    data = (tmp_path / "out" / "elite.zip").read_bytes()
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        # The notes of the author stay in the catalogue; a user gets the set alone.
        assert archive.namelist() == ["cover.png", "panel.json", "panel.ru.json"]
    assert build_sets.build(folder)[0] == data  # the same set gives the same zip
    # The list for people is the text of the page the sets are downloaded from.
    listed = (tmp_path / "out" / "sets.md").read_text(encoding="utf-8")
    assert listed.splitlines()[-3:] == [
        f"- **Elite** — `elite.zip` — en, ru — {NEEDS}",
        "  - Flight and combat.",
        "  - Полёт и бой.",
    ]

    store = PanelStore(tmp_path / "panels")
    store.root.mkdir()
    assert store.import_set(data, "ru") == "elite"
    assert store.panels["elite"].panel.buttons[0].label == "Шасси"


def test_the_list_for_the_program_says_what_is_shown_and_what_the_zip_has_to_be(tmp_path):
    macro = {"id": "dock", "type": "macro", "steps": [{"keys": "KeyN"}, {"keys": "Enter"}]}
    panel = {**ELITE, "window": "E.exe", "buttons": [*ELITE["buttons"], macro]}
    write_set(tmp_path / "sets", panel=panel, panel_ru_json={"name": "Элита"})
    bare = {key: value for key, value in ELITE.items() if key != "cover"} | {"name": "Bare"}
    (write_set(tmp_path / "sets", "bare", bare) / "cover.png").unlink()
    assert build_sets.main([str(tmp_path / "out")], sources=(tmp_path / "sets",)) == 0

    out = built(tmp_path / "out")
    assert out["format"] == LIST_FORMAT and [one["name"] for one in out["sets"]] == [
        "bare",
        "elite",
    ]
    assert SetsList.model_validate(out).sets[0].cover is None  # the program reads what was written
    elite = out["sets"][1]
    data = (tmp_path / "out" / "elite.zip").read_bytes()
    assert (elite["size"], elite["sha256"]) == (len(data), hashlib.sha256(data).hexdigest())
    assert (elite["format"], elite["needs"], elite["language"]) == (8, "0.16.0", "en")
    assert (elite["window"], elite["buttons"], elite["macros"]) == ("E.exe", 2, 1)
    assert base64.b64decode(elite["cover"]) == PNG
    # The language of the set first; a translation without a description has the set's.
    assert list(elite["texts"]) == ["en", "ru"]
    assert elite["texts"]["ru"] == {"name": "Элита", "about": "Flight and combat."}
    # The page for people does not say the same description twice.
    listed = (tmp_path / "out" / "sets.md").read_text(encoding="utf-8")
    assert listed.splitlines()[-2:] == [
        f"- **Elite** — `elite.zip` — en, ru — {NEEDS}",
        "  - Flight and combat.",
    ]


def test_the_list_takes_no_set_that_is_not_what_it_says():
    good = {
        "name": "elite",
        "size": 10,
        "sha256": "0" * 64,
        "format": 8,
        "needs": "0.16.0",
        "language": "en",
        "buttons": 1,
        "macros": 0,
        "texts": {"en": {"name": "Elite", "about": " Flight\nand combat. "}},
    }
    assert ListedSet.model_validate(good).texts["en"].about == "Flight and combat."
    large = base64.b64encode(PNG + b"\x00" * MAX_COVER_BYTES).decode()
    for wrong in (
        {"name": "../elite"},  # the address of a zip is made of the name
        {"name": "Elite"},
        {"sha256": "0" * 63},
        {"size": 0},
        {"needs": "soon"},
        {"texts": {}},
        {"texts": {"english": {"name": "Elite", "about": "Flight."}}},
        {"texts": {"en": {"name": "Elite", "about": ""}}},
        {"texts": {"en": {"name": "Elite", "about": "   "}}},  # spaces are no text
        {"texts": {"en": {"name": " ", "about": "Flight."}}},
        {"language": "ru"},  # the set has no texts in the language it says
        {"cover": "not base64!"},
        {"cover": base64.b64encode(b"MZ a program").decode()},
        {"cover": large},
        {"address": "https://example.com/elite.zip"},  # nothing sends the program elsewhere
    ):
        with pytest.raises(ValidationError):
            ListedSet.model_validate(good | wrong)
    # A file without the number of its format is no list.
    with pytest.raises(ValidationError):
        SetsList.model_validate({"sets": [good]})
    assert SetsList.model_validate({"format": LIST_FORMAT, "sets": [good]}).sets


def test_the_page_for_people_shows_a_description_as_text(tmp_path):
    marked = {**ELITE, "name": "E*lite", "about": "Use *both* [sticks](x) <b>now</b>."}
    write_set(tmp_path / "sets", panel=marked)
    assert build_sets.main([str(tmp_path / "out")], sources=(tmp_path / "sets",)) == 0
    listed = (tmp_path / "out" / "sets.md").read_text(encoding="utf-8")
    assert listed.splitlines()[-2:] == [
        f"- **E\\*lite** — `elite.zip` — en — {NEEDS}",
        "  - Use \\*both\\* \\[sticks\\](x) \\<b\\>now\\</b\\>.",
    ]
    # The list for the program has the texts as they are: it shows no marks.
    assert built(tmp_path / "out")["sets"][0]["texts"]["en"]["about"] == marked["about"]


def test_a_set_with_macros_names_the_window_they_press_keys_in(tmp_path, capsys):
    macro = {"id": "dock", "type": "macro", "steps": [{"keys": "KeyN"}, {"keys": "Enter"}]}
    write_set(tmp_path / "sets", panel={**ELITE, "buttons": [macro]})
    assert build_sets.main([str(tmp_path / "out")], sources=(tmp_path / "sets",)) == 1
    assert 'FAIL elite: panel.json: a set with macros says the "window"' in capsys.readouterr().out
    write_set(tmp_path / "bound", panel={**ELITE, "window": "E.exe", "buttons": [macro]})
    assert build_sets.main([str(tmp_path / "out")], sources=(tmp_path / "bound",)) == 0
    assert built(tmp_path / "out")["sets"][0]["macros"] == 1


@pytest.mark.parametrize(
    ("name", "panel", "files", "problem"),
    [
        ("Elite", ELITE, {}, "name the folder with small Latin letters"),
        ("elite_2", ELITE, {}, "name the folder with small Latin letters"),
        ("elite", ELITE | {"language": None}, {}, "say the language of the texts"),
        ("elite", ELITE | {"about": None, "format": 7}, {}, 'say what the set is for, in "about"'),
        ("elite", ELITE | {"about": " "}, {}, 'say what the set is for, in "about"'),
        (
            "elite",
            ELITE | {"about": "See www.example.com"},
            {},
            "panel.json: a description is plain text, without links",
        ),
        (
            "elite",
            ELITE | {"about": "Ask name@example.com"},
            {},
            "panel.json: a description is plain text, without links",
        ),
        (
            "elite",
            ELITE | {"name": "www.example.com"},
            {},
            "panel.json: a name is plain text, without links",
        ),
        (
            "elite",
            ELITE,
            {"panel_ru_json": {"about": "Смотрите https://example.com"}},
            "panel.ru.json: a description is plain text, without links",
        ),
        ("elite", ELITE, {"spare.png": PNG}, "spare.png: the set does not use this file"),
        ("elite", ELITE, {"notes.txt": b"hello"}, "notes.txt: the set does not use this file"),
        ("elite", ELITE, {"cover.png": b"MZ not a picture"}, "cover.png: not a PNG"),
        (
            "elite",
            ELITE,
            {"cover.png": PNG + b"\x00" * MAX_COVER_BYTES},
            "cover.png: the cover of a set of the catalogue is up to 100 KB",
        ),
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
    left = sorted(path.name for path in (tmp_path / "out").iterdir())
    assert left == ["good.zip", "sets.json", "sets.md"]
    assert "good.zip" in (tmp_path / "out" / "sets.md").read_text(encoding="utf-8")
    assert [one["name"] for one in built(tmp_path / "out")["sets"]] == ["good"]


def test_two_sets_cannot_share_a_name(tmp_path, capsys):
    write_set(tmp_path / "sets")
    write_set(tmp_path / "samples")
    assert build_sets.main([], sources=(tmp_path / "sets", tmp_path / "samples")) == 1
    assert "FAIL elite: two sets have this name" in capsys.readouterr().out
