"""The list of the sets of the catalogue, as the program reads it.

``tools/build_sets.py`` writes the list into ``sets.json`` next to the zips of
the sets, and the editor shows it and installs a set from it (see PLAN.md).
The tool and the program share these models: what the one writes, the other
reads, and what does not fit them is not a list.

The PC asks GitHub for the list and for a set only when the user asks for
them in the editor. The requests say nothing about the user or the PC.
"""

from __future__ import annotations

import base64
import binascii
import hashlib
import http.client
import json
import ssl
import urllib.request
from collections.abc import Callable
from typing import Annotated, Literal

import truststore
from pydantic import (
    BaseModel,
    ConfigDict,
    Field,
    ValidationError,
    field_validator,
    model_validator,
)

from game_remote import __version__
from game_remote.panels import (
    MAX_ABOUT,
    MAX_SET_BYTES,
    image_extension,
    one_paragraph,
    short_error,
)

LIST_FILE = "sets.json"
# What "format" in the list says. It grows by one when the list changes so that
# the program before the change cannot read it: that program asks for an update.
LIST_FORMAT = 1
# The name of a set: of its folder in the catalogue, of its zip and of the
# folder of the game on a PC. The address of a zip is made of nothing else.
SET_NAME = r"^[a-z0-9]+(-[a-z0-9]+)*$"
MAX_SET_NAME = 40
# ponytail: the covers are in the list itself, as they are in the sets. With a
# hundred sets the list is megabytes: then the tool makes small pictures of
# them, or they go into files of their own.
MAX_COVER_BYTES = 100_000
MAX_SETS = 2000
# Where the catalogue is: the release that the workflow "Sets" keeps. The
# address is the program's own. A list names its sets, and the name of a
# set, checked by SET_NAME, is all that is ever added to the address: no
# list sends the program to another place.
ADDRESS = "https://github.com/godsfear/game-remote/releases/download/panel-sets/"
MAX_LIST_BYTES = 20_000_000
# Gives a file of the catalogue by its name, and no more of it than so many
# bytes and one: see ``download``.
Download = Callable[[str, int], bytes]


class NewerList(ValueError):
    """The list is of a newer program: this one is to be updated."""


class NoCatalogue(OSError):
    """Test mode has no folder of the catalogue: nothing was asked of GitHub,
    so it is not GitHub that did not answer."""


class Changed(ValueError):
    """The zip of a set is not the one the list names. While the catalogue
    is being updated the list and the zips differ for a minute, so this is
    a reason to try again, not a sign of harm."""


class ListedTexts(BaseModel):
    """What a set is called and what it is for, in one language."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=60)
    about: str = Field(min_length=1, max_length=MAX_ABOUT)

    # Before the lengths are looked at: a text of spaces only is no text.
    @field_validator("name", "about", mode="before")
    @classmethod
    def _texts_of_one_paragraph(cls, value: object) -> object:
        return one_paragraph(value) if isinstance(value, str) else value


class ListedSet(BaseModel):
    """One set of the catalogue: what is shown of it before it is downloaded,
    and what its zip has to be."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(pattern=SET_NAME, max_length=MAX_SET_NAME)
    # The zip of the set: it is taken only when it is of this size and sum.
    size: int = Field(ge=1, le=MAX_SET_BYTES)
    sha256: str = Field(pattern=r"^[0-9a-f]{64}$")
    # The format of the file of the panel, and the first version of the
    # program that reads it: a program of an older format offers no install.
    format: int = Field(ge=1)
    needs: str = Field(pattern=r"^\d+\.\d+\.\d+$")
    # The window the set is bound to, and how many macros press keys in it.
    window: str | None = Field(default=None, max_length=260)
    buttons: int = Field(ge=0, le=200)
    macros: int = Field(ge=0, le=200)
    # The cover of the set, its file in base64; None when the set has none.
    cover: str | None = None
    # The language the set is written in, and its texts in that language
    # and in those of its translations.
    language: str = Field(pattern=r"^[a-z]{2}$")
    texts: dict[Annotated[str, Field(pattern=r"^[a-z]{2}$")], ListedTexts] = Field(min_length=1)

    @field_validator("cover")
    @classmethod
    def _a_picture_that_is_not_large(cls, value: str | None) -> str | None:
        if value is None:
            return None
        try:
            data = base64.b64decode(value, validate=True)
        except (binascii.Error, ValueError):
            raise ValueError("the cover is not base64") from None
        if len(data) > MAX_COVER_BYTES:
            raise ValueError(f"the cover is larger than {MAX_COVER_BYTES // 1000} KB")
        if image_extension(data) is None:
            raise ValueError("the cover is not a PNG, JPEG or WebP picture")
        return value

    @model_validator(mode="after")
    def _texts_in_the_language_of_the_set(self) -> ListedSet:
        if self.language not in self.texts:
            raise ValueError("the set has no texts in its own language")
        return self


class SetsList(BaseModel):
    model_config = ConfigDict(extra="forbid")

    # Without the number a file is no list: by it alone a list of a newer
    # program is told from a file that is damaged.
    format: Literal[1]
    sets: list[ListedSet] = Field(default_factory=list, max_length=MAX_SETS)


def download(name: str, limit: int, timeout: float = 15.0) -> bytes:
    """A file of the catalogue; of one that is larger than ``limit``, its first
    ``limit + 1`` bytes, by which whoever asked sees that it is. An OSError
    when GitHub did not give the file."""
    headers = {"User-Agent": f"GameRemote/{__version__}"}
    request = urllib.request.Request(ADDRESS + name, headers=headers)
    # Windows checks the certificate, as it does for the question about a new version.
    context = truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)
    try:
        with urllib.request.urlopen(request, timeout=timeout, context=context) as reply:
            return reply.read(limit + 1)
    except http.client.HTTPException as error:
        raise OSError(f"GitHub answered what is no answer: {error}") from error


def read_list(data: bytes) -> SetsList:
    """The list that ``sets.json`` holds. NewerList when it is of a newer
    program; another ValueError says why it is no list at all."""
    if len(data) > MAX_LIST_BYTES:
        raise ValueError("the list of sets is too large")
    try:
        raw = json.loads(data)
    except (ValueError, RecursionError) as error:
        raise ValueError("the list of sets is not JSON") from error
    number = raw.get("format") if isinstance(raw, dict) else None
    if isinstance(number, int) and number > LIST_FORMAT:
        raise NewerList("the list of sets is of a newer program")
    try:
        return SetsList.model_validate(raw)
    except ValidationError as error:
        raise ValueError(short_error(error)) from error


def fetch_list(download: Download) -> SetsList:
    return read_list(download(LIST_FILE, MAX_LIST_BYTES))


def fetch_set(download: Download, one: ListedSet) -> bytes:
    """The zip of a set, taken only when it is, byte for byte, the one the
    list names: Changed when it is not."""
    data = download(f"{one.name}.zip", one.size)
    if len(data) != one.size or hashlib.sha256(data).hexdigest() != one.sha256:
        raise Changed(f"{one.name}.zip is not the set the list names")
    return data
