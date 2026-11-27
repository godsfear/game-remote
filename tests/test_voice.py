import pytest

from game_remote.panels import Panel
from game_remote.voice import ALIKE_PHRASES, MAX_PHRASES, advice, phrases, replies, spoken


@pytest.mark.parametrize(
    ("command", "said"),
    [
        ("Шасси", ["шасси"]),
        ("свет; фары", ["свет", "фары"]),
        ("[выпустить;]шасси", ["выпустить шасси", "шасси"]),
        ("[убрать;поднять] шасси; шасси вверх", ["убрать шасси", "поднять шасси", "шасси вверх"]),
        ("Взлёт,  разрешаю!", ["взлёт разрешаю"]),
        ("свет;;свет", ["свет"]),
        ("SCM ↔ NAV", ["scm nav"]),
    ],
)
def test_a_command_stands_for_its_phrases(command, said):
    assert phrases(command) == said


@pytest.mark.parametrize(
    ("command", "wrong"),
    [
        ("[выпустить шасси", "not closed"),
        ("выпустить] шасси", "not closed"),
        ("[выпустить [быстро;]] шасси", "inside another"),
        ("↔", "no word"),
        ("[;]", "no word"),
        ("[а;б][в;г][д;е][ж;з][и;к]", "more than"),
        ("[;]" * 40, "more than"),
    ],
)
def test_a_command_written_wrong_says_what_is_wrong(command, wrong):
    with pytest.raises(ValueError, match=wrong):
        phrases(command)


def test_a_command_may_stand_for_as_many_phrases_as_the_limit():
    assert len(phrases("[1;2;3;4;5;6] [а;б;в;г]")) == MAX_PHRASES


def test_the_answers_of_a_button():
    assert replies("Шасси выпущены; Шасси внизу;") == ["Шасси выпущены", "Шасси внизу"]
    assert replies(" ; ") == []


def panel(*buttons: dict) -> Panel:
    return Panel.model_validate(
        {"name": "x", "format": 5, "buttons": [{"keys": "KeyA", **b} for b in buttons]}
    )


def test_advice_is_given_on_the_command_or_else_on_the_label():
    found = advice(
        panel(
            {"id": "gear", "label": "Шасси"},
            {"id": "lights", "label": "Lights", "voice": "свет;фары"},
            {"id": "map", "label": "Карта"},
            {"id": "signs", "label": "↔"},  # nothing to say: nothing to warn of
        )
    )
    assert found == {}


def test_a_label_is_said_as_it_stands():
    """A label is not a command: its ";" and "[" are what its author wrote."""
    buttons = panel(
        {"id": "a", "label": "Огонь ["},
        {"id": "b", "label": "Свет; фары"},
        {"id": "c", "label": "Щиты [перед]"},
        {"id": "d", "label": "Свет; фары", "voice": "свет;фары"},
    ).buttons
    assert [spoken(button) for button in buttons] == [
        ["огонь"],
        ["свет фары"],
        ["щиты перед"],
        ["свет", "фары"],
    ]


def test_a_panel_of_many_phrases_is_not_compared_without_end():
    """A set comes from a stranger. The same phrase is found wherever it is;
    likeness is looked for among the first phrases of the panel only."""
    count = ALIKE_PHRASES // 2 + 1  # two phrases a button: the last one is past the limit
    many = [
        {"id": f"b{n}", "label": str(n), "voice": f"слово{n:03}а;замок{n:03}б"}
        for n in range(count)
    ]
    found = advice(panel(*many, {"id": "twin", "label": "x", "voice": "слово000а"}))
    # (The phrases have numbers in them, which every button is told too.)
    assert found["b0"][-1] == ["same", "x"] and found["twin"][-1] == ["same", "0"]
    assert found["b1"][-1] == ["alike", "0"] and found[f"b{count - 1}"] == [["digits"]]


def test_advice_names_what_is_wrong_with_a_command():
    found = advice(
        panel(
            {"id": "f2", "label": "F2"},
            {"id": "vtol", "label": "VTOL режим"},
            {"id": "go", "label": "Пуск"},
            {"id": "n", "label": "N"},
            {"id": "yes", "label": "x", "voice": "давай"},
            {"id": "gear", "label": "Шасси"},
            {"id": "wheels", "label": "Колёса", "voice": "[выпустить;] шасси"},
            {"id": "lights", "label": "Фары"},
            {"id": "phase", "label": "Фазы"},
        )
    )
    assert found == {
        "f2": [["digits"], ["short"]],
        "vtol": [["mixed"]],
        "n": [["short"]],
        "yes": [["common"]],
        "gear": [["same", "Колёса"]],
        "wheels": [["same", "Шасси"]],
        "lights": [["alike", "Фазы"]],
        "phase": [["alike", "Фары"]],
    }


def test_the_same_phrase_is_told_before_one_that_is_alike():
    found = advice(
        panel(
            {"id": "a", "label": "Фары"},
            {"id": "b", "label": "Фазы"},
            {"id": "c", "label": "Свет", "voice": "фары"},
        )
    )
    assert found["a"] == [["same", "Свет"]] and found["b"] == [["alike", "Фары"]]
