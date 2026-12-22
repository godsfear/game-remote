"""Panels: one folder per game with ``panel.json`` and its button images.

The folder is also the exchange format: zip it and you have a panel file.

    panels/
      x4/
        panel.json
        map.png
"""

from __future__ import annotations

import contextlib
import functools
import io
import json
import logging
import lzma
import re
import secrets
import shutil
import tempfile
import time
import zipfile
import zlib
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator, model_validator

from game_remote.config import system_language
from game_remote.files import replace_file
from game_remote.input.keys import Combo
from game_remote.voice import phrases
from game_remote.web import sample_dir, web_dir

log = logging.getLogger(__name__)

PANEL_FILE = "panel.json"
# What "format" in panel.json says. It grows by one when the file changes so
# that the program before the change cannot read it: that program then says
# "update me" (NewerFormat) instead of naming the field it stumbled over.
# Every file the program writes carries this number (see panel_text). A set
# written by hand does not: when the number grows, a file that uses what is
# new and says an older number is refused (see parse_panel).
#   1  what the versions up to 0.7.0 read
#   2  macros: buttons of the type "macro" with their "steps"
#   3  a button is put together: the "tile" of the panel under the "sign" of
#      the button, in the "sign_color" and with the "sign_glow" of the panel.
#      The signs the program ships belong to the format: a new one is a new number.
#   4  a button of more than one cell: its "width" and "height"
#   5  a button is pressed by voice: its "voice", and what the program
#      answers, its "reply" and "reply_off"
#   6  a toggle is told by voice what to be: its "voice_on" and "voice_off"
#   7  the key "Pause". The keys the program presses belong to the format,
#      like the signs: a new one is a new number.
#   8  what a set is for: the "about" of the panel
FORMAT = 8
# The keys that came after format 1, each with the format it came with.
NEW_KEYS = {"Pause": 7}
# The ready-made panel a new user starts with: Star Citizen with the keys the
# game has by default. It ships with the program as a set, in ``samples``.
SAMPLE_ID = "star-citizen"
# Folder of the demo panel that earlier versions created on the first run.
OLD_DEMO_ID = "demo"
ID_PATTERN = r"^[A-Za-z0-9_-]{1,40}$"
IMAGE_PATTERN = r"^[A-Za-z0-9_-][A-Za-z0-9_. -]{0,80}\.(png|jpg|jpeg|webp)$"
# A sign of one's own: a picture with a clear background, of which only the
# shape is taken. A JPEG has no clear background.
_SIGN_FILE_RE = re.compile(r"^[A-Za-z0-9_-][A-Za-z0-9_. -]{0,80}\.(png|webp)$")
_ID_RE = re.compile(ID_PATTERN)
_IMAGE_RE = re.compile(IMAGE_PATTERN)
# Names the editor gives to uploaded images; only these are ever cleaned up.
_UPLOAD_RE = re.compile(r"^img-[0-9a-f]{12}\.(png|jpg|webp)$")
# Device names of Windows: a folder cannot be called like one of them.
_RESERVED_RE = re.compile(r"^(con|prn|aux|nul|com[0-9]|lpt[0-9])$")
MAX_IMAGE_BYTES = 2_000_000
# A set that arrives as a zip: the whole file, one of its texts, the files it may hold
# (a picture and a sign for every button, a cover, a background, a tile and the
# translations). The program reads every set it writes.
MAX_SET_BYTES = 50_000_000
MAX_SET_TEXT_BYTES = 1_000_000
MAX_SET_FILES = 450
MAX_SCREENS = 8
# How many cells a button may take across, and down.
MAX_SPAN = 4
# How long the voice command of a button and one of its answers may be.
MAX_VOICE = 120
MAX_REPLY = 200
# How long the description of a panel may be.
MAX_ABOUT = 200
# A macro: how many steps, how long one of them holds its keys or waits, and
# how long the whole of it may take.
MAX_STEPS = 20
MAX_STEP_MS = 5_000
MAX_MACRO_MS = 30_000
UNUSED_IMAGE_SECONDS = 600


class ImageError(ValueError):
    """An uploaded file is not an image this program accepts."""


class NewerFormat(ValueError):
    """The panel was written by a newer version of the program than this one."""

    def __init__(self) -> None:
        super().__init__("made for a newer version of Game Remote: update the program")


class HasMacros(Exception):
    """An imported set has macros, and nobody said yet that they are welcome."""

    def __init__(self, count: int, window: str | None) -> None:
        super().__init__(f"the set has {count} macros")
        self.count = count
        self.window = window


class TargetChanged(Exception):
    """The set shown in the replacement dialog is no longer current."""


MAX_NAME = 60  # the longest name of a game


def game_of(name: str, window: str | None) -> str:
    """Which game a set belongs to: sets of one game are variants, and one of
    them is active. Bound sets share an executable, the name of the program is
    all the PC knows of a window. Unbound sets share a display name."""
    if window:
        return "exe:" + window.lower()
    return "name:" + name.strip().casefold()


class SameName(Exception):
    """An imported set is called like a game that is on the PC already, and
    nobody said yet whether it replaces that game or stands next to it."""

    def __init__(self, panel_id: str, name: str, target: str) -> None:
        super().__init__(f"a game called {name!r} is here already")
        self.panel_id = panel_id
        self.name = name
        self.target = target


@functools.cache
def sign_names() -> frozenset[str]:
    """Names of the signs that ship with the program (``web/shared/signs``)."""
    index = web_dir("shared") / "signs" / "index.json"
    groups = json.loads(index.read_text(encoding="utf-8"))
    return frozenset(name for group in groups for name in group["signs"])


def is_file(sign: str | None) -> bool:
    """Whether the sign of a button is a file of its panel. A sign of the
    library is named without a dot."""
    return bool(sign) and "." in sign


def image_extension(data: bytes) -> str | None:
    """File extension for PNG, JPEG or WebP data, judged by its first bytes."""
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if data.startswith(b"\xff\xd8\xff"):
        return "jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "webp"
    return None


def one_paragraph(text: str | None) -> str | None:
    """A description as it is kept: one paragraph, without the breaks of
    lines and the spaces around that a hand or a field of a page left in it.
    However it came, from a file, a set or the editor, it is read the same."""
    return None if text is None else " ".join(text.split())


class Step(BaseModel):
    """One step of a macro: keys that are pressed, and a pause after them."""

    model_config = ConfigDict(extra="forbid")

    # Like the keys of a button.
    keys: str
    # How long the keys stay down, in milliseconds. None: as long as in a tap.
    hold: int | None = Field(default=None, ge=1, le=MAX_STEP_MS)
    # The pause before the next step, in milliseconds.
    wait: int = Field(default=0, ge=0, le=MAX_STEP_MS)

    @field_validator("keys")
    @classmethod
    def _normalise_keys(cls, value: str) -> str:
        return Combo.parse(value).serialize()

    @property
    def combo(self) -> Combo:
        return Combo.parse(self.keys)


class Button(BaseModel):
    model_config = ConfigDict(extra="forbid")

    id: str = Field(pattern=ID_PATTERN)
    label: str = Field(default="", max_length=40)
    # KeyboardEvent.code values joined by "+", e.g. "ControlLeft+KeyR". Every
    # button has them but a macro, whose steps have their own.
    keys: str | None = None
    # tap: a short press. hold: the keys stay down while the finger is on the button.
    # toggle: a short press too, and the button shows whether what it switches is on.
    # macro: one touch presses the keys of its steps one after another.
    type: Literal["tap", "hold", "toggle", "macro"] = "tap"
    # What a macro presses, in this order.
    steps: list[Step] = Field(default_factory=list, max_length=MAX_STEPS)
    # A toggle that is on when the program starts. The program does not see the
    # game: it counts its own presses from this state.
    on: bool = False
    color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    # A file in the panel folder: the whole face of the button.
    image: str | None = Field(default=None, pattern=IMAGE_PATTERN)
    # What is drawn on the button over its picture, over the tile of the panel
    # or over its colour: a sign of the library ("power") or a file in the
    # panel folder ("gear.png"). Only its shape counts; the panel colours it.
    sign: str | None = None
    # Which of the panel's screens shows the button: an index into ``screens``.
    screen: int = Field(default=0, ge=0, lt=MAX_SCREENS)
    # How many cells of the grid the button takes, across and down. A button
    # wider than the panel has columns is drawn as wide as the panel.
    width: int = Field(default=1, ge=1, le=MAX_SPAN)
    height: int = Field(default=1, ge=1, le=MAX_SPAN)
    # What is said to press the button by voice, written as it sounds: "свет",
    # "свет;фары", "[выпустить;]шасси" (see ``voice``). Without it the label is said.
    voice: str | None = Field(default=None, max_length=MAX_VOICE)
    # What is said to a toggle to have it on, and to have it off, written like
    # ``voice``: "выпустить шасси", "убрать шасси". A toggle that is so already
    # is not pressed. ``voice`` turns it to the other of what it is, as a touch does.
    voice_on: str | None = Field(default=None, max_length=MAX_VOICE)
    voice_off: str | None = Field(default=None, max_length=MAX_VOICE)
    # What the program answers aloud when the button is pressed by voice; of
    # several answers divided by ";" it says one. A toggle answers ``reply``
    # when it turns on and ``reply_off`` when it turns off. Without an answer
    # the label is said.
    reply: str | None = Field(default=None, max_length=MAX_REPLY)
    reply_off: str | None = Field(default=None, max_length=MAX_REPLY)

    @field_validator("keys")
    @classmethod
    def _normalise_keys(cls, value: str | None) -> str | None:
        return None if value is None else Combo.parse(value).serialize()

    @field_validator("voice", "voice_on", "voice_off")
    @classmethod
    def _a_command_that_can_be_said(cls, value: str | None) -> str | None:
        if value is not None:
            phrases(value)  # a ValueError says what is wrong
        return value

    @field_validator("sign")
    @classmethod
    def _a_sign_of_the_library_or_a_file(cls, value: str | None) -> str | None:
        if value is None or _SIGN_FILE_RE.match(value) or value in sign_names():
            return value
        if "." in value:
            raise ValueError("a sign of one's own is a .png or .webp file of the panel")
        raise ValueError(f"the program has no sign {value!r}")

    @model_validator(mode="after")
    def _what_only_a_toggle_has(self) -> Button:
        if self.on and self.type != "toggle":
            raise ValueError('"on" is for a button of the type "toggle"')
        for name in ("reply_off", "voice_on", "voice_off"):
            if getattr(self, name) is not None and self.type != "toggle":
                raise ValueError(f'"{name}" is for a button of the type "toggle"')
        return self

    @model_validator(mode="after")
    def _keys_or_steps(self) -> Button:
        if self.type != "macro":
            if self.keys is None:
                raise ValueError('the button has no "keys"')
            if self.steps:
                raise ValueError('"steps" are for a button of the type "macro"')
            return self
        if self.keys is not None:
            raise ValueError('a macro has "steps" and no "keys" of its own')
        if not self.steps:
            raise ValueError('a macro has "steps"')
        if self.duration_ms() > MAX_MACRO_MS:
            raise ValueError(f"the macro takes longer than {MAX_MACRO_MS // 1000} seconds")
        return self

    def duration_ms(self) -> int:
        """How long a macro holds keys and waits; a tap is counted as nothing."""
        return sum((step.hold or 0) + step.wait for step in self.steps)

    @property
    def combo(self) -> Combo:
        """The keys of a button that is not a macro."""
        return Combo.parse(self.keys or "")

    def keys_label(self) -> str:
        """The keys as a person reads them; of a macro, step by step."""
        if self.type == "macro":
            return ", ".join(step.combo.label() for step in self.steps)
        return self.combo.label()


class Panel(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Every format this program reads; FORMAT is the newest of them.
    format: Literal[1, 2, 3, 4, 5, 6, 7, 8] = 1
    # Only in a panel that is shared as a set (see PanelSet): the language its
    # texts are in, e.g. "en". A panel in the user's own folder does not carry it.
    language: str | None = Field(default=None, pattern=r"^[a-z]{2}$")
    name: str = Field(min_length=1, max_length=MAX_NAME)
    # A line or two about the panel as a set: what it is for and what to know
    # before it is installed. Shown where a set is chosen.
    about: str | None = Field(default=None, max_length=MAX_ABOUT)
    columns: int = Field(default=3, ge=1, le=8)
    # Optional exe name of the game, e.g. "X4.exe". When set, presses are
    # rejected unless that program has focus.
    window: str | None = Field(default=None, max_length=260)
    # Picture of the game for the list of games; a file in the panel folder.
    cover: str | None = Field(default=None, pattern=IMAGE_PATTERN)
    # Picture behind the buttons on the phone; a file in the panel folder.
    background: str | None = Field(default=None, pattern=IMAGE_PATTERN)
    # Picture under every button that has none of its own; a file in the panel
    # folder. Without it such a button shows its colour.
    tile: str | None = Field(default=None, pattern=IMAGE_PATTERN)
    # The colour the signs of the buttons are drawn in, and the colour a sign
    # glows in while its button is pressed, its toggle is on or its macro runs.
    # Without the first the signs are white, without the second they never glow.
    sign_color: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    sign_glow: str | None = Field(default=None, pattern=r"^#[0-9a-fA-F]{6}$")
    # fill: the buttons share the whole screen. square: they stay square and
    # sit in the middle, so a background shows around them.
    shape: Literal["fill", "square"] = "fill"
    # Names of the screens the buttons are grouped into; the phone switches
    # between them with tabs. Empty: every button is on the one screen.
    screens: list[Annotated[str, Field(min_length=1, max_length=24)]] = Field(
        default_factory=list, max_length=MAX_SCREENS
    )
    buttons: list[Button] = Field(default_factory=list, max_length=200)

    @field_validator("about")
    @classmethod
    def _a_description_of_one_paragraph(cls, value: str | None) -> str | None:
        return one_paragraph(value)

    @model_validator(mode="after")
    def _unique_button_ids(self) -> Panel:
        seen: set[str] = set()
        for button in self.buttons:
            if button.id in seen:
                raise ValueError(f"button id {button.id!r} is used twice")
            seen.add(button.id)
        return self

    @model_validator(mode="after")
    def _buttons_on_existing_screens(self) -> Panel:
        count = max(1, len(self.screens))
        for button in self.buttons:
            if button.screen >= count:
                raise ValueError(f"button {button.id!r} is on a screen the panel does not have")
        return self

    def button(self, button_id: str) -> Button | None:
        return next((b for b in self.buttons if b.id == button_id), None)

    def macros(self) -> int:
        """How many of the buttons are macros."""
        return sum(button.type == "macro" for button in self.buttons)

    def needs_format(self) -> int:
        """The first format that holds what this panel has."""
        pressed = [b.keys or "" for b in self.buttons]
        pressed += [step.keys for b in self.buttons for step in b.steps]
        keys = {key for combo in pressed for key in combo.split("+")}
        return max([self._format_of_fields(), *(NEW_KEYS.get(key, 1) for key in keys)])

    def _format_of_fields(self) -> int:
        """The first format that holds the fields of this panel, whatever keys it presses."""
        # A field that is there and empty is a field all the same.
        if self.about is not None:
            return 8
        if any((b.voice_on, b.voice_off) != (None, None) for b in self.buttons):
            return 6
        if any((b.voice, b.reply, b.reply_off) != (None, None, None) for b in self.buttons):
            return 5
        if any(b.width > 1 or b.height > 1 for b in self.buttons):
            return 4
        if self.tile or self.sign_color or self.sign_glow or any(b.sign for b in self.buttons):
            return 3
        return 2 if self.macros() else 1

    def images(self) -> set[str]:
        """Names of the picture files the panel shows."""
        names = {self.cover, self.background, self.tile, *(b.image for b in self.buttons)}
        names.update(b.sign for b in self.buttons if is_file(b.sign))
        return {name for name in names if name}


@dataclass(frozen=True)
class LoadedPanel:
    id: str
    folder: Path
    panel: Panel
    # Valid only for this load of this particular file, including across a
    # delete/recreate with the same id. Unrelated reloads reuse the instance.
    version: str = field(default_factory=lambda: secrets.token_hex(16), compare=False)

    @property
    def game(self) -> str:
        return game_of(self.panel.name, self.panel.window)

    def _version(self, name: str) -> int | None:
        """A number that changes when the file of the picture does: its time."""
        try:
            return (self.folder / name).stat().st_mtime_ns // 1_000_000
        except OSError:
            return None

    def _url(self, name: str | None) -> str | None:
        """Address of a picture of this panel. It carries the time of the file,
        so a page that is open fetches a picture again when it changed, also
        when the new file has the name of the old one."""
        if not name:
            return None
        version = self._version(name)
        return f"/panel-files/{self.id}/{name}" + (f"?v={version}" if version else "")

    def _sign_url(self, sign: str | None) -> str | None:
        """Address of the sign of a button: of the library, or a file of this panel."""
        return self._url(sign) if not sign or is_file(sign) else f"/shared/signs/{sign}.svg"

    def versions(self) -> dict[str, int | None]:
        """The time of every picture of the panel, by file name. The editor
        puts it into its addresses, like ``_url`` does for the phone."""
        return {name: self._version(name) for name in sorted(self.panel.images())}

    def full(self) -> dict:
        """Everything, for the editor on the PC."""
        return {"id": self.id, **self.panel.model_dump()}

    def public(self) -> dict:
        """What the phone needs to draw the panel. The codes of the keys stay
        on the PC: the phone is told only how a person reads them, to write
        them onto the buttons when its owner asks for that."""
        return {
            "id": self.id,
            "name": self.panel.name,
            "columns": self.panel.columns,
            "shape": self.panel.shape,
            "cover": self._url(self.panel.cover),
            "background": self._url(self.panel.background),
            "tile": self._url(self.panel.tile),
            "sign_color": self.panel.sign_color,
            "sign_glow": self.panel.sign_glow,
            "screens": self.panel.screens,
            "buttons": [
                {
                    "id": b.id,
                    "label": b.label,
                    "type": b.type,
                    "on": b.on,
                    "color": b.color,
                    "image": self._url(b.image),
                    "sign": self._sign_url(b.sign),
                    "screen": b.screen,
                    "width": b.width,
                    "height": b.height,
                    "keys_label": b.keys_label(),
                }
                for b in self.panel.buttons
            ],
        }

    def image_path(self, name: str, used_only: bool = True) -> Path | None:
        """Path of an image of this panel.

        The phone only gets files the panel shows (``used_only``). The editor
        also needs a picture that was uploaded a moment ago and is not saved
        into the panel yet.
        """
        used = name in self.panel.images()
        if not _IMAGE_RE.match(name) or (used_only and not used):
            return None
        path = self.folder / name
        return path if path.is_file() else None


def parse_panel(data: object) -> Panel:
    """The panel that a ``panel.json`` holds. A file of a newer version is told
    apart from a file with a mistake: its other fields are not even looked at."""
    newer = isinstance(data, dict) and isinstance(data.get("format"), (int, float))
    if newer and data["format"] > FORMAT:
        raise NewerFormat
    panel = Panel.model_validate(data)
    # A program before what the panel has takes a file that says an older
    # number, or none, for a file it can read, and stumbles over what is new:
    # such a file has to say what it is.
    needs = panel.needs_format()
    if data.get("format", 1) < needs:
        what = {
            2: "a macro",
            3: "signs or a tile",
            4: "a button of more than one cell",
            5: "a voice command or a reply",
            6: "a command that turns on or off",
            7: "the Pause key",
            8: "a description",
        }[needs]
        raise ValueError(f'a panel with {what} says "format": {needs}')
    return panel


def panel_text(panel: Panel) -> str:
    """The panel as ``panel.json`` holds it: only what differs from what the
    program takes when a field is missing. The file stays short enough to be
    read and edited by hand."""
    data = panel.model_dump(exclude_none=True, exclude_defaults=True)
    # A file this program writes is of this program's format, whatever number
    # the panel came with: an older program must see that it is not for it.
    data.pop("format", None)
    return json.dumps({"format": FORMAT, **data}, ensure_ascii=False, indent=2) + "\n"


def short_error(exc: Exception) -> str:
    if isinstance(exc, ValidationError):
        first = exc.errors()[0]
        where = ".".join(str(part) for part in first["loc"])
        return f"{where}: {first['msg']}" if where else first["msg"]
    return str(exc)


# -- sets: a panel as people share it ---------------------------------------------

_TRANSLATION_RE = re.compile(r"^panel\.([a-z]{2})\.json$")
# panel.json and whatever looks like a translation; read_set says if one is misnamed.
_SET_TEXT_RE = re.compile(r"^panel(\.[A-Za-z0-9_-]+)?\.json$")


class Translation(BaseModel):
    """The texts of a panel in one more language: ``panel.ru.json`` next to
    ``panel.json``. Keys and pictures are the same in every language."""

    model_config = ConfigDict(extra="forbid")

    name: str | None = Field(default=None, min_length=1, max_length=60)
    # The description of the set in this language.
    about: str | None = Field(default=None, max_length=MAX_ABOUT)
    # Every screen of the panel, in the panel's order.
    screens: list[Annotated[str, Field(min_length=1, max_length=24)]] | None = None
    # Button id -> label. A button that is not listed keeps the label it has.
    labels: dict[str, Annotated[str, Field(max_length=40)]] = Field(default_factory=dict)
    # Button id -> its voice command and its answers in this language. A button
    # that is not listed has none here: a command of another language is of no
    # use, and its label of this language is said.
    voice: dict[str, Annotated[str, Field(max_length=MAX_VOICE)]] = Field(default_factory=dict)
    voice_on: dict[str, Annotated[str, Field(max_length=MAX_VOICE)]] = Field(default_factory=dict)
    voice_off: dict[str, Annotated[str, Field(max_length=MAX_VOICE)]] = Field(default_factory=dict)
    reply: dict[str, Annotated[str, Field(max_length=MAX_REPLY)]] = Field(default_factory=dict)
    reply_off: dict[str, Annotated[str, Field(max_length=MAX_REPLY)]] = Field(default_factory=dict)

    @field_validator("about")
    @classmethod
    def _a_description_of_one_paragraph(cls, value: str | None) -> str | None:
        return one_paragraph(value)

    @field_validator("voice", "voice_on", "voice_off")
    @classmethod
    def _commands_that_can_be_said(cls, value: dict[str, str]) -> dict[str, str]:
        for command in value.values():
            phrases(command)  # a ValueError says what is wrong
        return value

    def says(self) -> bool:
        """Whether the translation has anything of the voice."""
        return bool(self.voice or self.reply or self.reply_off or self.turns())

    def turns(self) -> bool:
        """Whether it has a command that turns a toggle on or off."""
        return bool(self.voice_on or self.voice_off)


@dataclass(frozen=True)
class PanelSet:
    """A panel as people share it: the folder of a game with its pictures and,
    next to ``panel.json``, the same texts in other languages."""

    folder: Path
    panel: Panel
    translations: dict[str, Translation]

    def in_language(self, *wanted: str) -> Panel:
        """The panel a user gets: in the first of the ``wanted`` languages the
        set has, else in English, else in the language the set was written in.
        From then on it is a plain panel in one language."""
        for language in (*wanted, "en"):
            if language == self.panel.language:
                break
            texts = self.translations.get(language)
            if texts is not None:
                return self.panel.model_copy(
                    update={
                        "language": None,
                        "name": texts.name or self.panel.name,
                        # A description in another language says more than none.
                        "about": texts.about or self.panel.about,
                        "screens": texts.screens or self.panel.screens,
                        "buttons": [
                            button.model_copy(
                                update={
                                    "label": texts.labels.get(button.id, button.label),
                                    "voice": texts.voice.get(button.id),
                                    "voice_on": texts.voice_on.get(button.id),
                                    "voice_off": texts.voice_off.get(button.id),
                                    "reply": texts.reply.get(button.id),
                                    "reply_off": texts.reply_off.get(button.id),
                                }
                            )
                            for button in self.panel.buttons
                        ],
                    }
                )
        return self.panel.model_copy(update={"language": None})


def read_set(folder: Path) -> PanelSet:
    """Reads a set and checks that it is whole. A ValueError names the file
    that is wrong."""

    def read(name: str, parse: Callable[[object], BaseModel]) -> BaseModel:
        try:
            return parse(json.loads((folder / name).read_text(encoding="utf-8-sig")))
        except NewerFormat:
            raise  # not a mistake in a file: the whole set asks for another program
        except OSError as exc:  # without the path: for an import it is a temporary folder
            raise ValueError(f"{name}: {exc.strerror or exc}") from exc
        except ValueError as exc:
            raise ValueError(f"{name}: {short_error(exc)}") from exc

    if not (folder / PANEL_FILE).is_file():
        raise ValueError(f"there is no {PANEL_FILE} in the set")
    panel = read(PANEL_FILE, parse_panel)
    for name in sorted(panel.images()):
        if not (folder / name).is_file():
            raise ValueError(f"{PANEL_FILE}: the picture {name} is not in the set")
    translations: dict[str, Translation] = {}
    for path in sorted(folder.glob("panel.*.json")):
        match = _TRANSLATION_RE.match(path.name)
        if match is None:
            raise ValueError(f"{path.name}: a translation is called like panel.ru.json")
        texts = read(path.name, Translation.model_validate)
        if match[1] == panel.language:
            raise ValueError(f"{path.name}: {PANEL_FILE} is in this language already")
        if texts.screens is not None and len(texts.screens) != len(panel.screens):
            raise ValueError(f"{path.name}: the panel has {len(panel.screens)} screens")
        of_toggles = {name: getattr(texts, name) for name in ("reply_off", "voice_on", "voice_off")}
        named = {*texts.labels, *texts.voice, *texts.reply}.union(*of_toggles.values())
        unknown = sorted(named - {button.id for button in panel.buttons})
        if unknown:
            raise ValueError(f"{path.name}: the panel has no button {unknown[0]!r}")
        toggles = {button.id for button in panel.buttons if button.type == "toggle"}
        for name, of in of_toggles.items():
            if set(of) - toggles:
                raise ValueError(f'{path.name}: "{name}" is for a button of the type "toggle"')
        # The program before the voice stumbles over a translation that has it,
        # so the set has to say what it is, as a panel does.
        if texts.says() and panel.format < 5:
            raise ValueError(f'{path.name}: a set with voice commands says "format": 5')
        if texts.turns() and panel.format < 6:
            raise ValueError(
                f'{path.name}: a set with commands that turn on or off says "format": 6'
            )
        if texts.about is not None and panel.format < 8:
            raise ValueError(f'{path.name}: a set with a description says "format": 8')
        translations[match[1]] = texts
    return PanelSet(folder, panel, translations)


def pack_set(loaded: LoadedPanel, language: str | None) -> bytes:
    """The panel as a zip that another PC can import: ``panel.json``, marked
    with the language its texts are in, and the pictures it shows.

    A picture whose file is gone is left out of ``panel.json`` too: the phone
    shows that button without a picture, and the set stays whole."""
    found = {name for name in loaded.panel.images() if (loaded.folder / name).is_file()}

    def kept(name: str | None) -> str | None:
        # A sign of the library is no file: it is in every program of this format.
        return name if name in found or (name and not is_file(name)) else None

    source = loaded.panel
    panel = source.model_copy(
        update={
            "language": language,
            "cover": kept(source.cover),
            "background": kept(source.background),
            "tile": kept(source.tile),
            "buttons": [
                b.model_copy(update={"image": kept(b.image), "sign": kept(b.sign)})
                for b in source.buttons
            ],
        }
    )
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(PANEL_FILE, panel_text(panel))
        for name in sorted(found):
            archive.write(loaded.folder / name, name)
    return out.getvalue()


# What a damaged zip raises, depending on where the damage is and how the file
# was compressed. ValueError and OSError come from deep inside ``zipfile`` and
# the decompressors, with texts that say nothing to a user.
_BAD_ZIP = (zipfile.BadZipFile, zlib.error, lzma.LZMAError, EOFError, ValueError, OSError)


def unpack_set(data: bytes, folder: Path) -> None:
    """Writes the files of a zipped set into the empty ``folder``.

    The zip comes from a stranger. Only the texts and pictures of a set are
    taken, each under its own name: the folders inside the zip do not matter
    and cannot lead out of ``folder``. Sizes are counted while reading, not
    taken from what the zip declares. A ValueError says what is wrong.
    """
    try:
        archive = zipfile.ZipFile(io.BytesIO(data))
    except (*_BAD_ZIP, RuntimeError, NotImplementedError) as exc:
        raise ValueError("not a zip file this program can read") from exc
    with archive:
        taken = 0
        for info in archive.infolist():
            name = info.filename.replace("\\", "/").rsplit("/", 1)[-1]
            text = bool(_SET_TEXT_RE.match(name))
            # Windows ignores spaces before the dot when it looks for a device name.
            device = _RESERVED_RE.match(name.split(".")[0].strip().lower())
            if info.is_dir() or device or not (text or _IMAGE_RE.match(name)):
                continue  # a readme, a licence, the folders themselves
            taken += 1
            if taken > MAX_SET_FILES:
                raise ValueError("too many files in the set")
            if (folder / name).exists():
                raise ValueError(f"{name}: twice in the zip")
            limit = MAX_SET_TEXT_BYTES if text else MAX_IMAGE_BYTES
            try:
                with archive.open(info) as source:
                    content = source.read(limit + 1)
            except NotImplementedError as exc:  # before RuntimeError: it is one
                raise ValueError(f"{name}: packed in a way this program cannot read") from exc
            except RuntimeError as exc:
                raise ValueError(f"{name}: the zip file has a password") from exc
            except _BAD_ZIP as exc:
                raise ValueError(f"{name}: the zip file is damaged") from exc
            if len(content) > limit:
                raise ValueError(f"{name}: the file is too large")
            if not text and image_extension(content) is None:
                raise ValueError(f"{name}: not a PNG, JPEG or WebP picture")
            (folder / name).write_bytes(content)


class PanelStore:
    """Reads every panel folder. Files with mistakes are reported, not fatal."""

    def __init__(self, root: Path, trash: Path | None = None) -> None:
        self.root = root
        # Deleted panels are moved here, not erased.
        self.trash = trash or root.parent / "trash"
        self.panels: dict[str, LoadedPanel] = {}
        self.active_sets: dict[str, str] = {}
        self.errors: dict[str, str] = {}
        # Grows every time the panels are read again; the editor uses it to
        # notice changes it did not make itself.
        self.revision = 0
        self._signature: dict[Path, tuple[int, int]] = {}
        self._retry_read = False
        # True while import_set works in its thread: the watcher leaves the
        # folder alone, and the new panel is announced once, by the import.
        self._importing = False

    def _files(self) -> list[Path]:
        if not self.root.is_dir():
            return []
        # A folder that starts with a dot is a draft of install_set, not a game.
        return sorted(
            path
            for path in self.root.glob(f"*/{PANEL_FILE}")
            if path.is_file() and not path.parent.name.startswith(".")
        )

    @staticmethod
    def _stamp(path: Path) -> tuple[int, int]:
        stat = path.stat()
        return stat.st_mtime_ns, stat.st_size

    def signature(self) -> dict[Path, tuple[int, int]]:
        """Changes whenever a panel file is added, removed or edited."""
        result = {}
        for path in self._files():
            try:
                result[path] = self._stamp(path)
            except OSError:
                continue
        return result

    def load(self) -> None:
        panels: dict[str, LoadedPanel] = {}
        errors: dict[str, str] = {}
        signature = self.signature()
        retry = False
        for path in signature:
            panel_id = path.parent.name
            if not _ID_RE.match(panel_id):
                errors[panel_id] = "folder name: use only letters, digits, - and _"
                continue
            try:
                data = json.loads(path.read_text(encoding="utf-8-sig"))
                panel = parse_panel(data)
                old = self.get(panel_id)
                if old and old.panel == panel and self._signature.get(path) == signature[path]:
                    panels[panel_id] = old
                else:
                    panels[panel_id] = LoadedPanel(panel_id, path.parent, panel)
            except (OSError, ValueError) as exc:
                retry |= isinstance(exc, OSError)
                errors[panel_id] = short_error(exc)
                if errors[panel_id] != self.errors.get(panel_id):
                    log.warning("Panel %s was not loaded: %s", panel_id, errors[panel_id])
        # Preserve the user's choice even if a new alternative sorts first.
        # On upgrade or removal, use the first remaining folder in stable order.
        # A broken file must not authorize a different set. A missing file
        # inside an existing folder may also be an edit in progress.
        active = {}
        for game, pid in self.active_sets.items():
            if pid in panels or not _ID_RE.fullmatch(pid):
                continue
            if pid not in errors:
                try:
                    (self.root / pid).stat()
                except (FileNotFoundError, NotADirectoryError):
                    continue  # The folder itself was removed.
                except OSError as exc:
                    errors[pid] = short_error(exc)
                else:
                    errors[pid] = f"{PANEL_FILE} is unavailable"
                retry = True
            active[game] = pid
        for loaded in panels.values():
            if loaded.game not in active or self.active_sets.get(loaded.game) == loaded.id:
                active[loaded.game] = loaded.id
        unchanged = (
            self._retry_read
            and signature == self._signature
            and errors == self.errors
            and active == self.active_sets
            and panels == self.panels
        )
        self._retry_read = retry
        if unchanged:
            return
        self.panels, self.active_sets = panels, active
        self.errors, self._signature = errors, signature
        self.revision += 1

    def reload_if_changed(self) -> bool:
        if self._importing or (not self._retry_read and self.signature() == self._signature):
            return False
        previous = self.revision
        self.load()
        return previous != self.revision

    def get(self, panel_id: str) -> LoadedPanel | None:
        return self.panels.get(panel_id)

    def active(self, panel_id: str) -> LoadedPanel | None:
        loaded = self.get(panel_id)
        if loaded and self.active_sets.get(loaded.game) == panel_id:
            return loaded
        return None

    def alternatives(self) -> dict[str, str]:
        """Editor only: map every member of a group to its active set."""
        groups = {}
        for p in self.panels.values():
            groups.setdefault(p.game, []).append(p.id)
        return {
            panel_id: self.active_sets[game]
            for game, ids in groups.items()
            if len(ids) > 1 or self.active_sets[game] not in ids
            for panel_id in ids
        }

    def public(self) -> list[dict]:
        return [p.public() for p in self.panels.values() if self.active(p.id)]

    # -- changes made by the editor ---------------------------------------------

    def exists(self, panel_id: str) -> bool:
        return bool(_ID_RE.match(panel_id)) and (self.root / panel_id / PANEL_FILE).is_file()

    def matches_version(self, panel_id: str, version: str) -> bool:
        """Include edits the watcher hasn't seen, even with a preserved timestamp."""
        current = self.get(panel_id)
        if not current or current.version != version:
            return False
        path = current.folder / PANEL_FILE
        try:
            disk = parse_panel(json.loads(path.read_text(encoding="utf-8-sig")))
            return current.panel == disk and self._signature.get(path) == self._stamp(path)
        except (OSError, ValueError):
            return False

    def save(self, panel_id: str, panel: Panel) -> None:
        """Write the panel file and read the panels again."""
        if not _ID_RE.match(panel_id):
            raise ValueError(f"bad panel id {panel_id!r}")
        folder = self.root / panel_id
        folder.mkdir(parents=True, exist_ok=True)
        # Write next to the file and swap, so a crash never leaves half a file.
        temporary = folder / (PANEL_FILE + ".tmp")
        temporary.write_text(panel_text(panel), encoding="utf-8")
        replace_file(temporary, folder / PANEL_FILE)
        self._remove_unused_uploads(folder, panel)
        self.load()

    def add_image(self, panel_id: str, data: bytes) -> str:
        """Store an uploaded picture in the panel folder; returns its file name."""
        if not self.exists(panel_id):
            raise KeyError(panel_id)
        if len(data) > MAX_IMAGE_BYTES:
            raise ImageError("too_large")
        extension = image_extension(data)
        if extension is None:
            raise ImageError("not_an_image")
        name = f"img-{secrets.token_hex(6)}.{extension}"
        (self.root / panel_id / name).write_bytes(data)
        return name

    @staticmethod
    def _remove_unused_uploads(folder: Path, panel: Panel) -> None:
        """Delete replaced pictures. A fresh upload is kept: the page may not
        have saved the panel that points to it yet."""
        used = panel.images()
        for path in folder.glob("img-*"):
            if not _UPLOAD_RE.match(path.name) or path.name in used:
                continue
            with contextlib.suppress(OSError):
                if time.time() - path.stat().st_mtime > UNUSED_IMAGE_SECONDS:
                    path.unlink()

    def create(self, name: str) -> str:
        """Create an empty panel; returns its id (the folder name).

        A new game has no window yet, and games without a window that share a
        name are variants of one game: only one of them reaches the phones.
        So the game gets a name of its own, "New game 2" after "New game".
        """
        panel_id = self._free_id(name)
        taken = {loaded.game for loaded in self.panels.values()}
        title, number = name, 1
        while game_of(title, None) in taken:
            number += 1
            title = f"{name[: MAX_NAME - len(str(number)) - 1].rstrip()} {number}"
        self.save(panel_id, Panel(name=title))
        return panel_id

    def _free_id(self, name: str) -> str:
        """A folder name made from the name of the game that is not taken yet."""
        base = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")[:30].strip("-") or "game"
        if _RESERVED_RE.match(base):  # Windows cannot make a folder called "con" or "com1"
            base = f"game-{base}"
        panel_id, number = base, 1
        while (self.root / panel_id).exists():
            number += 1
            panel_id = f"{base}-{number}"
        return panel_id

    def import_set(
        self,
        data: bytes,
        *languages: str,
        same_name: Literal["add", "replace", "ask"] = "add",
        target: str | None = None,
        macros: bool = False,
    ) -> str:
        """Make the set in a zip a panel, in the first of ``languages`` the set
        has; returns its id. A ValueError says what is wrong with the file.

        A set with macros is taken only when ``macros`` says so; else nothing
        changes and HasMacros tells how many there are and in which window
        they would press their keys.

        ``same_name`` is what to do when a game of that name is here already:
        "add" the set next to it, "replace" the game confirmed by the
        ``target`` returned with SameName, or "ask", which changes nothing
        and raises SameName.
        """
        self._importing = True
        try:
            with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
                unpack_set(data, Path(temporary))
                panel_set = read_set(Path(temporary))
                if panel_set.panel.macros() and not macros:
                    raise HasMacros(panel_set.panel.macros(), panel_set.panel.window)
                name = panel_set.in_language(*languages).name
                # With several copies, "replace" should target the active one.
                twins = [
                    loaded.id
                    for loaded in self.panels.values()
                    if loaded.panel.name.strip().casefold() == name.strip().casefold()
                ]
                twin = next((pid for pid in twins if self.active(pid)), twins[0] if twins else None)
                if twin and (same_name == "ask" or (same_name == "replace" and not target)):
                    raise SameName(twin, name, self.panels[twin].version)
                if same_name == "replace" and target:
                    if not twin or self.panels[twin].version != target:
                        raise TargetChanged
                    panel_id = twin
                    self.install_set(panel_set, panel_id, *languages, target=target)
                else:
                    panel_id = self._free_id(panel_set.panel.name)
                    self.install_set(panel_set, panel_id, *languages)
            self.load()
        finally:
            self._importing = False
        return panel_id

    def delete(self, panel_id: str) -> bool:
        """Move the panel folder to the trash folder."""
        if not self.exists(panel_id):
            return False
        self._to_trash(panel_id)
        self.load()
        return True

    def _to_trash(self, panel_id: str) -> Path:
        """Moves the folder of the panel to the trash folder; returns where it is now."""
        self.trash.mkdir(parents=True, exist_ok=True)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        target, number = self.trash / f"{panel_id}-{stamp}", 1
        while target.exists():
            number += 1
            target = self.trash / f"{panel_id}-{stamp}-{number}"
        shutil.move(str(self.root / panel_id), str(target))
        return target

    def install_sample(self) -> bool:
        """Put the ready-made panel next to the user's own, so the phone has
        something to show. The caller remembers that it was done: a sample the
        user deleted does not come back.

        The demo panel of earlier versions gives way to it, unless it was edited.
        """
        if self._untouched_old_demo():
            self._to_trash(OLD_DEMO_ID)
            log.info("The demo panel of the earlier version was moved to the trash folder")
        if (self.root / SAMPLE_ID).exists():
            return False
        self.install_set(read_set(sample_dir(SAMPLE_ID)), SAMPLE_ID, system_language())
        return True

    def install_set(
        self, panel_set: PanelSet, panel_id: str, *languages: str, target: str | None = None
    ) -> None:
        """Make a set one of the user's panels, in one language (see
        ``PanelSet.in_language``). The caller chooses an id that is free, or
        says that the set replaces the panel of that id: then the old one is
        moved to the trash folder once the new one is ready."""
        panel = panel_set.in_language(*languages)
        # Built aside and moved in whole, so a failure leaves no half of a panel.
        draft = self.root / f".{panel_id}.tmp"
        shutil.rmtree(draft, ignore_errors=True)
        try:
            draft.mkdir(parents=True)
            for name in sorted(panel.images()):
                shutil.copyfile(panel_set.folder / name, draft / name)
            (draft / PANEL_FILE).write_text(panel_text(panel), encoding="utf-8")
            trashed = None
            if target:
                if not self.matches_version(panel_id, target):
                    raise TargetChanged
                trashed = self._to_trash(panel_id)
            try:
                replace_file(draft, self.root / panel_id)
            except OSError:
                # The old panel comes back: an import that failed changes nothing.
                if trashed is not None:
                    with contextlib.suppress(OSError):
                        shutil.move(str(trashed), str(self.root / panel_id))
                raise
        except (OSError, TargetChanged):
            shutil.rmtree(draft, ignore_errors=True)
            raise

    def _untouched_old_demo(self) -> bool:
        folder = self.root / OLD_DEMO_ID
        try:
            if [path.name for path in folder.iterdir()] != [PANEL_FILE]:
                return False
            data = json.loads((folder / PANEL_FILE).read_text(encoding="utf-8-sig"))
            panel = Panel.model_validate(data)
        except (OSError, ValueError):
            return False
        return panel in (demo_panel(russian=True), demo_panel(russian=False))


def demo_panel(russian: bool) -> Panel:
    """The panel earlier versions created on the first run. Kept to recognise
    one that nobody edited, and as a plain panel for the tests."""
    labels = (
        ("Карта", "Инвентарь", "Пауза", "Вперёд", "Бег", "Прыжок")
        if russian
        else ("Map", "Inventory", "Pause", "Forward", "Run", "Jump")
    )
    spec = (
        ("map", "KeyM", "tap", "#2b5fd9"),
        ("inventory", "KeyI", "tap", "#7a4fd1"),
        ("pause", "Escape", "tap", "#8a8f9c"),
        ("forward", "KeyW", "hold", "#2f9e62"),
        ("run", "ShiftLeft", "hold", "#c9822b"),
        ("jump", "Space", "tap", "#c44f6a"),
    )
    return Panel(
        name="Демо" if russian else "Demo",
        columns=3,
        buttons=[
            Button(id=bid, label=label, keys=keys, type=kind, color=color)
            for label, (bid, keys, kind, color) in zip(labels, spec, strict=True)
        ],
    )
