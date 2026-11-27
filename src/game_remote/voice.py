"""Voice commands: how the command of a button is written, and what is wrong
with a command before anybody says it. Hearing comes with the engine.

A button is pressed by saying its command: the text of its ``voice``, or its
label when it has none. A command may stand for several phrases, written the
way VoiceAttack has taught people to:

    свет;фары            either of the two
    [выпустить;]шасси    "шасси" and "выпустить шасси"

A command is written the way it sounds: the engine knows words, not letters.
"""

from __future__ import annotations

import difflib
import itertools
import math
import re

# How many phrases one command may stand for.
MAX_PHRASES = 24
# Two phrases this like each other are taken for one another: the mark a phrase
# has to reach to be heard (see the stand, ``tools/voice_bench.py``).
ALIKE = 0.75
# How many phrases of a panel are looked at for likeness. Every one is compared
# with every other, at every change of the panel, and a set comes from a
# stranger: two hundred buttons of twenty-four phrases would take half a minute.
ALIKE_PHRASES = 300

_SECTIONS_RE = re.compile(r"(?:[^\[\]]|\[[^\[\]]*\])*")
_SECTION_RE = re.compile(r"(\[[^\[\]]*\])")
# A ";" that divides the phrases of a command, not the choices of a section.
_OR_RE = re.compile(r";(?![^\[]*\])")
# The commonest words of Russian talk. The engine is given them next to the
# commands, so that it takes other talk for them and not for a command; a
# command that is one of them gives that up.
_COMMON = (
    "и в не на я что он с как а то все она так его но да ты к у же вы за бы по только "
    "мне было вот от меня еще нет о из ему теперь когда даже ну ли если уже или ни быть "
    "был него до вас опять вам ведь там потом себя ничего ей может они тут где есть надо "
    "для мы тебя их чем была сам без будто чего раз тоже себе под будет тогда кто этот "
    "того потому этого какой совсем здесь этом один почти мой тем чтобы сейчас были куда "
    "зачем всех никогда можно при наконец два об другой хоть после над больше тот через "
    "эти нас про всего них какая много разве три эту моя хорошо свою этой перед иногда "
    "лучше чуть том нельзя такой им более всегда конечно всю между давай пока очень это"
)
COMMON = frozenset(_COMMON.split())


def words(text: str) -> str:
    """A phrase as the engine is given it: small letters, words only. The "ё"
    stays: the engine knows "взлёт" and no "взлет"."""
    return " ".join(re.findall(r"[^\W_]+", text.lower()))


def plain(text: str) -> str:
    """A phrase as it is compared: with "ё" as "е", which is written either way."""
    return words(text).replace("ё", "е")


def phrases(command: str) -> list[str]:
    """Every phrase a command stands for, as the engine is given it. A
    ValueError says what is wrong with the way the command is written."""
    if not _SECTIONS_RE.fullmatch(command):
        raise ValueError('a "[" of the command is not closed, or stands inside another')
    many = ValueError(f"the command stands for more than {MAX_PHRASES} phrases")
    found: dict[str, None] = {}
    for phrase in _OR_RE.split(command):
        parts = [
            part[1:-1].split(";") if part.startswith("[") else [part]
            for part in _SECTION_RE.split(phrase)
        ]
        # Counted before they are written out: sections multiply.
        if math.prod(len(part) for part in parts) > 20 * MAX_PHRASES:
            raise many
        for choice in itertools.product(*parts):
            found.setdefault(words(" ".join(choice)))
    found.pop("", None)
    if not found:
        raise ValueError("the command has no word to say")
    if len(found) > MAX_PHRASES:
        raise many
    return list(found)


def replies(text: str) -> list[str]:
    """The answers of a button: the program says one of them."""
    return [reply.strip() for reply in text.split(";") if reply.strip()]


def spoken(button) -> list[str]:
    """The phrases that press a button: of its command, or else its label. A
    label is said as it stands: its ";" and "[" are not the marks of a command."""
    if button.voice:
        return phrases(button.voice)
    label = words(button.label)
    return [label] if label else []  # a label of signs only has nothing to say


def advice(panel) -> dict[str, list[list[str]]]:
    """What is wrong with the commands of a panel: button id -> what, each as
    [a word for it, the label of the other button when there is one].

        digits   a number is written in figures: the engine knows words
        mixed    letters of two alphabets in one phrase
        short    a phrase of one or two letters: such are heard worst
        common   a phrase that is one of the commonest words of talk
        same     another button has this very phrase
        alike    another button has a phrase much like this one
    """
    said = {button.id: spoken(button) for button in panel.buttons}
    found: dict[str, list[list[str]]] = {}
    for button in panel.buttons:
        mine = said[button.id]
        notes: list[list[str]] = []
        if any(re.search(r"\d", phrase) for phrase in mine):
            notes.append(["digits"])
        if any(re.search(r"[a-z]", phrase) and re.search(r"[а-яё]", phrase) for phrase in mine):
            notes.append(["mixed"])
        if any(len(phrase.replace(" ", "")) < 3 for phrase in mine):
            notes.append(["short"])
        if any(plain(phrase) in COMMON for phrase in mine):
            notes.append(["common"])
        if notes:
            found[button.id] = notes
    for button, other, what in _the_same_and_alike(panel.buttons, said):
        found.setdefault(button.id, []).append([what, other.label or other.id])
    return found


def _the_same_and_alike(buttons, said):
    """(button, another button, "same" or "alike") for every button that has a
    phrase of another button, or else one much like it. The first such other
    button is named."""
    # Every phrase with its button, in the order of the panel.
    every = [(plain(phrase), button) for button in buttons for phrase in said[button.id]]
    owners: dict[str, list] = {}
    for phrase, button in every:
        owners.setdefault(phrase, []).append(button)
    same = {}
    for mine in owners.values():
        for button in mine:
            other = next((one for one in mine if one.id != button.id), None)
            if other is not None:
                same.setdefault(button.id, other)
    alike: dict[str, object] = {}
    # One phrase is compared with many: the matcher keeps what it learns of
    # the second of the two, and the cheap marks are asked first.
    matcher = difflib.SequenceMatcher(None)
    looked = every[:ALIKE_PHRASES]
    for at, (phrase, button) in enumerate(looked):
        matcher.set_seq2(phrase)
        for earlier, other in looked[:at]:
            if other.id == button.id or earlier == phrase:
                continue
            if button.id in alike and other.id in alike:
                continue
            matcher.set_seq1(earlier)
            if (
                matcher.real_quick_ratio() >= ALIKE
                and matcher.quick_ratio() >= ALIKE
                and matcher.ratio() >= ALIKE
            ):
                alike.setdefault(button.id, other)
                alike.setdefault(other.id, button)
    for button in buttons:
        if button.id in same:
            yield button, same[button.id], "same"
        elif button.id in alike:
            yield button, alike[button.id], "alike"
