"""Voice commands: how the command of a button is written, what is wrong with
a command before anybody says it, and which command was said. All of it is
text; the sound is heard in ``listening``.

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
from collections.abc import Callable
from dataclasses import dataclass
from typing import TypeVar

T = TypeVar("T")


@dataclass(frozen=True)
class VoiceTarget:
    """The button and the version of its set when recording started."""

    button: tuple[str, str]
    version: str


# How many phrases one command may stand for.
MAX_PHRASES = 24
# A command is heard when what was said is this like one of its phrases, and
# this much more like it than like the phrases of any other button. Found by
# trial, with the stand ``tools/voice_bench.py``.
ALIKE = 0.75
LEAD = 0.1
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


def _commands(button) -> tuple[list[str], list[str], list[str]]:
    """The phrases of a button by what they do: press it (those of its
    command, or else its label), turn a toggle on, turn it off. A label is
    said as it stands: its ";" and "[" are not the marks of a command."""
    if button.voice:
        press = phrases(button.voice)
    else:
        label = words(button.label)
        press = [label] if label else []  # a label of signs only has nothing to say
    on = phrases(button.voice_on) if button.voice_on else []
    off = phrases(button.voice_off) if button.voice_off else []
    return press, on, off


def spoken(button) -> list[str]:
    """The phrases that press a button, each once."""
    press, on, off = _commands(button)
    return list(dict.fromkeys(press + on + off))


def wanted(button, phrase: str) -> bool | None:
    """What a phrase asks of a toggle: to be on, to be off, or (None) to be
    the other of what it is. A phrase that stands in two commands turns the
    toggle on before it turns it off, and either before it switches it."""
    _, on, off = _commands(button)
    return True if phrase in on else False if phrase in off else None


def nearest(text: str, phrases: list[str]) -> str:
    """Of the phrases of one button, the one that was said."""
    said = plain(text)
    return max(phrases, key=lambda one: difflib.SequenceMatcher(None, said, plain(one)).ratio())


# The common words are kept without "ё", as they are compared; the engine
# knows this one only with it, and would leave it out otherwise.
SPELT = {"еще": "ещё"}


def grammar(phrases: list[str], knows: Callable[[str], bool]) -> list[str]:
    """What the engine listens for: the phrases whose every word it knows, and
    the commonest words of talk that no phrase has, for it to take other talk
    for. A phrase with a word it does not know is left out whole: the engine
    would drop the word and hear the rest of the phrase as if it were all."""
    known = [phrase for phrase in phrases if all(knows(word) for word in phrase.split())]
    taken = {word for phrase in known for word in plain(phrase).split()}
    return [*dict.fromkeys(known), *sorted(SPELT.get(word, word) for word in COMMON - taken)]


def heard(text: str, commands: list[tuple[T, str]]) -> T | None:
    """What was said: of ``commands``, each a button and one of its phrases,
    the button whose phrase the text is, and no other button's nearly as much.
    The text has to be the phrase and nothing else: a command among other
    words is talk, not a command."""
    said = plain(text)
    if not said:
        return None
    marks: dict[T, float] = {}
    for button, phrase in commands:
        mark = difflib.SequenceMatcher(None, said, plain(phrase)).ratio()
        marks[button] = max(mark, marks.get(button, 0.0))
    best = sorted(marks.items(), key=lambda item: -item[1])[:2]
    if not best or best[0][1] < ALIKE:
        return None
    if len(best) > 1 and best[0][1] - best[1][1] < LEAD:
        return None  # two buttons answer to it: none is pressed
    return best[0][0]


def advice(panel, knows: Callable[[str], bool] | None = None) -> dict[str, list[list[str]]]:
    """What is wrong with the commands of a panel: button id -> what, each as
    [a word for it, and whom it is about: a word, or the label of a button].

        digits   a number is written in figures: the engine knows words
        mixed    letters of two alphabets in one phrase
        short    a phrase of one or two letters: such are heard worst
        common   a phrase that is one of the commonest words of talk
        unknown  a word the engine does not know: it never hears it. Told
                 only when ``knows`` is given, which asks the engine
        same     another button has this very phrase
        alike    another button has a phrase much like this one
        both     a phrase turns the toggle on and off: it turns it on
        oneway   a phrase that presses the toggle turns it on or off too:
                 it does not switch it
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
        if knows:
            strange = [word for phrase in mine for word in phrase.split() if not knows(word)]
            if strange:
                notes.append(["unknown", strange[0]])
        press, on, off = _commands(button)
        if set(on) & set(off):
            notes.append(["both"])
        oneway = [phrase for phrase in press if phrase in on or phrase in off]
        if oneway:
            notes.append(["oneway", oneway[0]])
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
