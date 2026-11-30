"""Checks the sets of the catalogue and packs each one into a zip.

    python tools/build_sets.py              # check only
    python tools/build_sets.py dist/sets    # check, then write <name>.zip of every set,
                                            # sets.json, the list of them for the program,
                                            # and sets.md, the same list for people

The catalogue is the folder ``sets`` and the set that ships inside the
program. A set passes when the program itself imports its zip in every
language the set has: the check is the same code a user's import runs, so
what the catalogue offers can be imported. On top of that a set of the
catalogue says its language and what it is for, has a cover the list can
carry and holds no file it does not use.
"""

from __future__ import annotations

import base64
import hashlib
import io
import json
import os
import re
import sys
import tempfile
import zipfile
from pathlib import Path

from pydantic import ValidationError

from game_remote.catalogue import (
    LIST_FILE,
    LIST_FORMAT,
    MAX_COVER_BYTES,
    MAX_SET_NAME,
    SET_NAME,
    ListedSet,
    ListedTexts,
    SetsList,
)
from game_remote.panels import (
    MAX_SET_BYTES,
    PANEL_FILE,
    Panel,
    PanelSet,
    PanelStore,
    read_set,
    short_error,
)

ROOT = Path(__file__).resolve().parents[1]
SOURCES = (ROOT / "sets", ROOT / "src" / "game_remote" / "samples")
# The name of the folder is the name of the zip and of the game's folder on a PC.
NAME = re.compile(SET_NAME)
# Notes of the author: where the pictures come from, what the keys assume.
NOTES = "README.md"
# The list of the sets for people, written next to the zips: the text of the
# page they are downloaded from.
INDEX = "sets.md"
INDEX_HEAD = """\
Готовые наборы кнопок для Game Remote. В версии 0.16.0 и новее их ставит кнопка \
«Каталог наборов» в редакторе на ПК. Можно и руками: скачайте zip нужной игры ниже и \
нажмите «Импортировать набор». Файл `sets.json` — список наборов, который читает \
программа. Как прислать свой набор: \
[sets/README.md](https://github.com/{repository}/blob/main/sets/README.md).

Ready-made sets of buttons for Game Remote. In version 0.16.0 and newer the button \
"Catalogue of sets" in the editor on the PC installs them. By hand too: download the zip \
of your game below and press "Import a set". The file `sets.json` is the list of the sets \
that the program reads. How to send your own set: \
[sets/README.md](https://github.com/{repository}/blob/main/sets/README.md).
"""
# GitHub Actions names the repository the workflow runs in.
REPOSITORY = os.environ.get("GITHUB_REPOSITORY", "godsfear/game-remote")
# The first version of the program that reads each format of the file of a
# panel. A set of the catalogue has a description, and that came with format
# 8: there is no set of an older format to name a version for.
NEEDS = {8: "0.16.0"}
# The name and the description of a set are plain text. The page of sets
# would make a link of an address of a site or of mail by itself.
LINK = re.compile(r"https?://|www\.|\S+@\S+\.\S+", re.IGNORECASE)
# What the page of sets, which is Markdown, would take for its marks.
MARKS = re.compile(r"([\\`*_\[\]<>~|])")


def plain(text: str) -> str:
    """A text for the page of sets, shown as the text it is and not as Markdown."""
    return MARKS.sub(r"\\\1", text)


def needs(panel: Panel) -> str:
    """The first version of the program that reads the set. An older one asks
    for an update, and the lists say for which."""
    return NEEDS[max(panel.format, panel.needs_format())]


def listed(name: str, data: bytes, panel_set: PanelSet) -> ListedSet:
    """What the list says of a set: its texts in every language it has, its
    cover, and the size and the sum its zip is taken by."""
    panel = panel_set.panel
    texts = {}
    for language in (panel.language, *panel_set.translations):
        shown = panel_set.in_language(language)
        texts[language] = ListedTexts(name=shown.name, about=shown.about)
    cover = (panel_set.folder / panel.cover).read_bytes() if panel.cover else None
    return ListedSet(
        name=name,
        size=len(data),
        sha256=hashlib.sha256(data).hexdigest(),
        format=max(panel.format, panel.needs_format()),
        needs=needs(panel),
        language=panel.language,
        window=panel.window,
        buttons=len(panel.buttons),
        macros=panel.macros(),
        cover=base64.b64encode(cover).decode("ascii") if cover else None,
        texts=texts,
    )


def build(folder: Path) -> tuple[bytes, ListedSet]:
    """The zip of the set in ``folder``, and what the list says of it. A
    ValueError says what is wrong with the set."""
    if not NAME.match(folder.name) or len(folder.name) > MAX_SET_NAME:
        raise ValueError("name the folder with small Latin letters, digits and -")
    panel_set = read_set(folder)
    panel = panel_set.panel
    if panel.language is None:
        raise ValueError(f'{PANEL_FILE}: say the language of the texts, e.g. "language": "en"')
    if not panel.about:
        # Whoever chooses a set reads it before the set is downloaded.
        raise ValueError(f'{PANEL_FILE}: say what the set is for, in "about"')
    if panel.cover and (folder / panel.cover).stat().st_size > MAX_COVER_BYTES:
        limit = MAX_COVER_BYTES // 1000
        raise ValueError(f"{panel.cover}: the cover of a set of the catalogue is up to {limit} KB")
    files = {PANEL_FILE, *panel.images()}
    files.update(f"panel.{language}.json" for language in panel_set.translations)
    unused = sorted(path.name for path in folder.iterdir() if path.name not in files | {NOTES})
    if unused:
        raise ValueError(f"{unused[0]}: the set does not use this file")
    if panel.macros() and not panel.window:
        # A macro runs only in the window of its game, and whoever imports the
        # set is shown that window.
        raise ValueError(f'{PANEL_FILE}: a set with macros says the "window" of its game')

    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        for name in sorted(files):
            # A fixed date: the same set gives the same zip, whenever it is built.
            entry = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            entry.compress_type = zipfile.ZIP_DEFLATED
            archive.writestr(entry, (folder / name).read_bytes())
    data = out.getvalue()
    if len(data) > MAX_SET_BYTES:
        raise ValueError("the set is larger than the program imports")

    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
        store = PanelStore(Path(temporary))
        for language in (panel.language, *panel_set.translations):
            store.import_set(data, language, macros=True)  # the catalogue is read by people
    try:
        one = listed(folder.name, data, panel_set)
    except ValidationError as error:  # what the list does not take, in a line
        raise ValueError(short_error(error)) from error
    # The language of the set comes first: a text a translation took from the
    # set is found wrong in the file of the set.
    for language, texts in one.texts.items():
        file = PANEL_FILE if language == one.language else f"panel.{language}.json"
        for what, text in (("name", texts.name), ("description", texts.about)):
            if LINK.search(text):
                raise ValueError(f"{file}: a {what} is plain text, without links")
    return data, one


def for_people(one: ListedSet) -> str:
    """The lines of a set on the page the zips are downloaded from."""
    name = plain(one.texts[one.language].name)
    languages = [one.language, *(code for code in one.texts if code != one.language)]
    line = f"- **{name}** — `{one.name}.zip` — {', '.join(languages)}"
    line += f" — нужен Game Remote {one.needs} или новее / needs Game Remote {one.needs} or newer"
    # A translation without a description of its own has the one of the set.
    said = dict.fromkeys(one.texts[code].about for code in languages)
    return "\n".join([line, *("  - " + plain(about) for about in said)])


def catalogue(sources: tuple[Path, ...] = SOURCES) -> list[Path]:
    """The folders of the sets, by name."""
    folders = [path for source in sources if source.is_dir() for path in source.iterdir()]
    return sorted((path for path in folders if path.is_dir()), key=lambda path: path.name)


def main(argv: list[str], sources: tuple[Path, ...] = SOURCES) -> int:
    if len(argv) > 1 or (argv and argv[0].startswith("-")):  # "--help" is not a folder
        print(__doc__)
        return 2
    target = Path(argv[0]) if argv else None
    if target is not None:
        target.mkdir(parents=True, exist_ok=True)
    failed = False
    seen: set[str] = set()
    sets: list[ListedSet] = []
    for folder in catalogue(sources):
        try:
            if folder.name in seen:
                raise ValueError("two sets have this name")
            seen.add(folder.name)
            data, one = build(folder)
        except (OSError, ValueError) as error:
            failed = True
            print(f"FAIL {folder.name}: {error}")
            continue
        print(f"ok   {folder.name}: {len(data)} bytes")
        sets.append(one)
        if target is not None:
            (target / f"{folder.name}.zip").write_bytes(data)
    if target is not None:
        program = SetsList(format=LIST_FORMAT, sets=sets).model_dump()
        text = json.dumps(program, ensure_ascii=False, indent=2) + "\n"
        (target / LIST_FILE).write_text(text, encoding="utf-8")
        people = [INDEX_HEAD.format(repository=REPOSITORY), *(for_people(one) for one in sets)]
        (target / INDEX).write_text("\n".join(people) + "\n", encoding="utf-8")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
