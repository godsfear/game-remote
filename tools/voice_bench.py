"""A stand for voice commands: which engine understands the commands of a
panel best, said by one's own voice into one's own microphone.

It is not a part of the program. It hears a command while a key is held,
gives the sound to every engine in turn and prints what each heard, which
command it took that for and how long it thought. At the end it counts, for
every engine, how many commands it got right and what it took the others for.

The engines need what the program does not, and models that are fetched
apart (``PLAN.md``, "After 0.12: voice commands"). Run it with

    uv run --no-project --python 3.12 --with sherpa-onnx --with sentencepiece
        --with vosk --with sounddevice --with numpy python -I tools/voice_bench.py
        COMMANDS --sherpa FOLDER --vosk FOLDER

``COMMANDS`` is a text file, a command to a line: ``landing-gear: шасси``.
The name before the colon is the button; several lines may name one button.

    --rounds 3          every command is asked for three times, in turn
    --free 15           nothing is asked for: say what you like, fifteen times, a
                        sentence at a time, and see what is taken for a command
                        (other talk should be taken for none)
    --key rctrl         the key to hold while speaking (a name below or a number)
    --device 3          the microphone (--devices lists them)
    --keep FOLDER       every take is saved there as a WAV, named by its command
    --wav FILE...       no microphone: the takes are read from files, and the
                        name of a file up to the last "-" says what was said
"""

import argparse
import collections
import ctypes
import difflib
import json
import re
import sys
import time
import wave
from pathlib import Path

import numpy

RATE = 16000
# A command is heard when it is this like what was said, and this much more
# like it than the next one. Both are to be found by trial.
LEAST, LEAD = 0.75, 0.1
# The keys to hold while speaking: what --key says, the code of Windows, and
# what the person at the microphone is told to hold.
KEYS = {
    "rctrl": (0xA3, "правый Ctrl"),
    "ralt": (0xA5, "правый Alt"),
    "rshift": (0xA1, "правый Shift"),
    "caps": (0x14, "Caps Lock"),
    "mouse4": (0x05, "боковую кнопку мыши «назад»"),
    "mouse5": (0x06, "боковую кнопку мыши «вперёд»"),
}


def words(text: str) -> str:
    """A phrase as an engine is given it: small letters, words only. The "ё"
    stays: the dictionary of Vosk has "взлёт" and no "взлет"."""
    return " ".join(re.findall(r"[a-zа-яё0-9]+", text.lower()))


def plain(text: str) -> str:
    """A phrase as it is compared: with "ё" as "е", which engines write either way."""
    return words(text).replace("ё", "е")


def read_commands(path: Path) -> list[tuple[str, str]]:
    """(button, phrase) of every line ``button: phrase`` of the file."""
    lines = [line.split("#")[0] for line in path.read_text(encoding="utf-8").splitlines()]
    pairs = [line.split(":", 1) for line in lines if ":" in line]
    return [(button.strip(), words(phrase)) for button, phrase in pairs if words(phrase)]


def best(heard: str, commands, inside: bool = False) -> tuple[str | None, float]:
    """The button whose command was said, or None, and how like it was. With
    ``inside`` a command counts when it stands among other words: then it is
    looked for in every run of as many words as it has."""
    heard = plain(heard)
    if not heard:
        return None, 0.0
    said = heard.split()
    marks: dict[str, float] = {}
    for button, phrase in commands:
        phrase = plain(phrase)
        size = len(phrase.split()) if inside else len(said)
        runs = {" ".join(said[at : at + size]) for at in range(max(1, len(said) - size + 1))}
        mark = max(difflib.SequenceMatcher(None, run, phrase).ratio() for run in runs)
        marks[button] = max(mark, marks.get(button, 0.0))
    first, second = (sorted(marks.items(), key=lambda item: -item[1]) + [(None, 0.0)])[:2]
    sure = first[1] >= LEAST and first[1] - second[1] >= LEAD
    return (first[0] if sure else None), first[1]


class Sherpa:
    """sherpa-onnx with a streaming model that writes any word. With ``hints``
    the commands are given to it as hotwords: it leans towards them."""

    def __init__(self, folder: Path, commands, hints: bool):
        import sherpa_onnx

        self.name = "sherpa+подсказки" if hints else "sherpa"
        files = {
            part: next(folder.rglob(f"{part}*.onnx")) for part in ("encoder", "decoder", "joiner")
        }
        tokens = next(folder.rglob("tokens.txt"))
        self.recognizer = sherpa_onnx.OnlineRecognizer.from_transducer(
            tokens=str(tokens),
            **{part: str(path) for part, path in files.items()},
            decoding_method="modified_beam_search" if hints else "greedy_search",
            hotwords_score=2.0,
        )
        self.hints = None
        if hints:
            import sentencepiece

            # A hotword is given in the pieces the model writes words of.
            pieces = sentencepiece.SentencePieceProcessor(
                model_file=str(next(folder.rglob("bpe.model")))
            )
            phrases = sorted({phrase for _, phrase in commands})
            self.hints = "/".join(
                " ".join(pieces.encode(phrase, out_type=str)) for phrase in phrases
            )

    def hear(self, sound: numpy.ndarray) -> str:
        stream = (
            self.recognizer.create_stream(self.hints)
            if self.hints
            else self.recognizer.create_stream()
        )
        stream.accept_waveform(RATE, sound)
        stream.accept_waveform(
            RATE, numpy.zeros(RATE // 2, dtype=numpy.float32)
        )  # lets the last word out
        stream.input_finished()
        while self.recognizer.is_ready(stream):
            self.recognizer.decode_stream(stream)
        return self.recognizer.get_result(stream)


# The commonest words of Russian talk. Given to Vosk next to the commands, they
# are what it takes other talk for: without them it has only commands to choose of.
OTHER = (
    "и в не на я что он с как а то все она так его но да ты к у же вы за бы по только "
    "мне было вот от меня еще нет о из ему теперь когда даже ну ли если уже или ни быть "
    "был него до вас опять вам ведь там потом себя ничего ей может они тут где есть надо "
    "для мы тебя их чем была сам без будто чего раз тоже себе под будет тогда кто этот "
    "того потому этого какой совсем здесь этом один почти мой тем чтобы сейчас были куда "
    "зачем всех никогда можно при наконец два об другой хоть после над больше тот через "
    "эти нас про всего них какая много разве три эту моя хорошо свою этой перед иногда "
    "лучше чуть том нельзя такой им более всегда конечно всю между давай пока очень это"
)


class Vosk:
    """Vosk with the commands as its whole grammar: it writes only their words.
    With ``other`` it has common words too, to take other talk for."""

    def __init__(self, folder: Path, commands, other: bool = False):
        import vosk

        self.name = "vosk+прочие слова" if other else "vosk+список"
        vosk.SetLogLevel(-1)
        model = vosk.Model(str(next(folder.rglob("am")).parent))
        phrases = sorted({phrase for _, phrase in commands})
        if other:
            taken = {word for phrase in phrases for word in phrase.split()}
            phrases = [*phrases, *(word for word in OTHER.split() if word not in taken)]
        # A word the model does not know is dropped from the phrase without a word.
        words = sorted({word for phrase in phrases for word in phrase.split()})
        self.unknown = [word for word in words if model.vosk_model_find_word(word) < 0]
        self.recognizer = vosk.KaldiRecognizer(
            model, RATE, json.dumps([*phrases, "[unk]"], ensure_ascii=False)
        )

    def hear(self, sound: numpy.ndarray) -> str:
        self.recognizer.AcceptWaveform((sound * 32767).astype(numpy.int16).tobytes())
        return json.loads(self.recognizer.FinalResult())["text"].replace("[unk]", "").strip()


def read_wav(path: Path) -> numpy.ndarray:
    with wave.open(str(path)) as file:
        if (file.getframerate(), file.getnchannels(), file.getsampwidth()) != (RATE, 1, 2):
            raise SystemExit(f"{path.name}: нужен WAV 16 кГц, моно, 16 бит")
        return (
            numpy.frombuffer(file.readframes(file.getnframes()), dtype=numpy.int16).astype(
                numpy.float32
            )
            / 32768
        )


def write_wav(path: Path, sound: numpy.ndarray) -> None:
    with wave.open(str(path), "wb") as file:
        file.setparams((1, 2, RATE, 0, "NONE", "NONE"))
        file.writeframes((sound * 32767).astype(numpy.int16).tobytes())


def takes_of_microphone(key: int, key_name: str, device, asked):
    """(what was asked for, the sound) of every take: one take is what the
    microphone hears while the key is held, and a moment before."""
    import sounddevice

    held = lambda: ctypes.windll.user32.GetAsyncKeyState(key) & 0x8000  # noqa: E731
    microphone = sounddevice.query_devices(device, "input")["name"]
    print(f"Микрофон: {microphone}. Говорить, пока зажат {key_name}. Проб: {len(asked)}.")
    before: collections.deque = collections.deque(maxlen=8)  # about a quarter of a second
    taken: list[numpy.ndarray] = []
    state = {"on": False}

    def listen(chunk, frames, when, status):
        (taken if state["on"] else before).append(chunk[:, 0].copy())

    with sounddevice.InputStream(
        samplerate=RATE, channels=1, dtype="float32", blocksize=512, device=device, callback=listen
    ):
        for number, wanted in enumerate(asked, 1):
            what = f"Скажите: «{wanted}»" if wanted else "Скажите что угодно, одну фразу"
            print(f"\n{number} из {len(asked)}. {what} — зажмите {key_name}, пока говорите.")
            waited = time.monotonic()
            while not held():
                time.sleep(0.01)
                if time.monotonic() - waited > 20:  # nothing is heard without the key
                    print(f"  жду: {key_name} не нажат. Другую клавишу задаёт --key.", flush=True)
                    waited = time.monotonic()
            taken[:] = list(before)
            state["on"] = True
            print("  ● слушаю…", flush=True)
            while held():
                time.sleep(0.01)
            time.sleep(0.15)  # the end of the word comes after the finger
            state["on"] = False
            sound = numpy.concatenate(taken) if taken else numpy.zeros(0, dtype=numpy.float32)
            if len(sound) < RATE // 4:
                print("  слишком коротко: держите клавишу всё время, пока говорите")
                continue
            loud = float(numpy.abs(sound).max())
            print(f"  {len(sound) / RATE:.1f} с, громкость {loud:.2f}")
            if loud < 0.02:
                print("  микрофон почти молчит: тот ли он? Список даёт --devices, выбор --device.")
            yield wanted, sound


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawTextHelpFormatter
    )
    parser.add_argument("commands", type=Path, nargs="?")
    parser.add_argument("--sherpa", type=Path)
    parser.add_argument("--vosk", type=Path)
    parser.add_argument("--rounds", type=int, default=3)
    parser.add_argument("--free", type=int, nargs="?", const=15, default=0)
    parser.add_argument("--key", default="rctrl")
    parser.add_argument("--device", type=int)
    parser.add_argument("--devices", action="store_true")
    parser.add_argument("--keep", type=Path)
    parser.add_argument("--wav", type=Path, nargs="+")
    args = parser.parse_args()
    if args.devices:
        import sounddevice

        print(sounddevice.query_devices())
        return
    if not args.commands:
        parser.error("нужен файл команд")
    commands = read_commands(args.commands)
    phrase_of: dict[str, str] = {}  # the first line of a button is asked for
    for button, phrase in commands:
        phrase_of.setdefault(button, phrase)

    engines = []
    if args.sherpa:
        engines.append(Sherpa(args.sherpa, commands, hints=True))
    if args.vosk:
        engines += [Vosk(args.vosk, commands, other=True), Vosk(args.vosk, commands)]
        if engines[-1].unknown:
            print("Vosk не знает слов:", ", ".join(engines[-1].unknown), "— из команд они выпадут.")
    if not engines:
        parser.error("нужен хотя бы один движок: --sherpa или --vosk")

    if args.wav:
        takes = ((path.stem.rsplit("-", 1)[0], read_wav(path)) for path in args.wav)
    else:
        key, key_name = KEYS.get(args.key) or (int(args.key, 0), f"клавишу {args.key}")
        asked = [phrase_of[b] for _ in range(args.rounds) for b in phrase_of]
        if args.free:
            asked = [None] * args.free
        takes = takes_of_microphone(key, key_name, args.device, asked)
    button_of = {plain(phrase): button for button, phrase in commands}

    # What is heard is taken for a command in two ways: when it is the command
    # and nothing else, or when the command stands among other words.
    ways = {"целиком": False, "в речи": True}
    # engine and way -> the takes: (what was said, what it was taken for, milliseconds)
    heard: dict[str, list] = {f"{engine.name}, {way}": [] for engine in engines for way in ways}
    count = 0
    try:
        for wanted, sound in takes:
            count += 1
            # What was said: a button, when the take is named by one or by its command.
            said = button_of.get(plain(wanted or ""), wanted if wanted in phrase_of else None)
            if args.keep:
                args.keep.mkdir(parents=True, exist_ok=True)
                write_wav(args.keep / f"{said or 'other'}-{int(time.time() * 1000)}.wav", sound)
            for engine in engines:
                start = time.perf_counter()
                text = engine.hear(sound)
                spent = (time.perf_counter() - start) * 1000
                for way, inside in ways.items():
                    button, mark = best(text, commands, inside)
                    heard[f"{engine.name}, {way}"].append((said, button, spent))
                    sign = " " if said is None else ("+" if button == said else "-")
                    taken = f"{button or 'ничего'} ({mark:.2f})"
                    if not inside:  # the other way shows in the count at the end
                        print(f"  {sign} {engine.name:17} «{text}» → {taken}, {spent:.0f} мс")
    except KeyboardInterrupt:
        pass

    print(f"\nВсего проб: {count}")
    for name, rows in heard.items():
        if not rows:
            continue
        known = [row for row in rows if row[0]]
        right = sum(said == button for said, button, _ in known)
        wrong = collections.Counter(
            f"{said} → {button or 'ничего'}" for said, button, _ in known if said != button
        )
        pressed = sum(button is not None for said, button, _ in rows if not said)
        mean = sum(spent for *_, spent in rows) / len(rows)
        line = f"{name:26} верно {right} из {len(known)}" if known else f"{name:26}"
        if len(rows) > len(known):
            line += (
                f"; посторонняя речь принята за команду {pressed} раз из {len(rows) - len(known)}"
            )
        print(f"{line}; в среднем {mean:.0f} мс")
        for miss, times in wrong.most_common():
            print(f"    {miss}: {times}")


if __name__ == "__main__":
    main()
