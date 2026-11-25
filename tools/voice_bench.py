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
    --free              nothing is asked for: say what you like, and see what
                        is taken for a command (other talk should be taken for none)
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
KEYS = {"rctrl": 0xA3, "ralt": 0xA5, "rshift": 0xA1, "caps": 0x14, "mouse4": 0x05, "mouse5": 0x06}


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


def best(heard: str, commands: list[tuple[str, str]]) -> tuple[str | None, float]:
    """The button whose command was said, or None, and how like it was."""
    heard = plain(heard)
    if not heard:
        return None, 0.0
    marks: dict[str, float] = {}
    for button, phrase in commands:
        mark = difflib.SequenceMatcher(None, heard, plain(phrase)).ratio()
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


class Vosk:
    """Vosk with the commands as its whole grammar: it writes only their words."""

    name = "vosk+список"

    def __init__(self, folder: Path, commands):
        import vosk

        vosk.SetLogLevel(-1)
        model = vosk.Model(str(next(folder.rglob("am")).parent))
        phrases = sorted({phrase for _, phrase in commands})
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


def takes_of_microphone(key: int, device, asked):
    """(what was asked for, the sound) of every take: one take is what the
    microphone hears while the key is held, and a moment before."""
    import sounddevice

    held = lambda: ctypes.windll.user32.GetAsyncKeyState(key) & 0x8000  # noqa: E731
    before: collections.deque = collections.deque(maxlen=8)  # about a quarter of a second
    taken: list[numpy.ndarray] = []
    state = {"on": False}

    def listen(chunk, frames, when, status):
        (taken if state["on"] else before).append(chunk[:, 0].copy())

    with sounddevice.InputStream(
        samplerate=RATE, channels=1, dtype="float32", blocksize=512, device=device, callback=listen
    ):
        for wanted in asked:
            print(
                f"\nСкажите: «{wanted}»" if wanted else "\nГоворите",
                "— держите клавишу, пока говорите.",
                flush=True,
            )
            while not held():
                time.sleep(0.01)
            taken[:] = list(before)
            state["on"] = True
            while held():
                time.sleep(0.01)
            time.sleep(0.15)  # the end of the word comes after the finger
            state["on"] = False
            sound = numpy.concatenate(taken) if taken else numpy.zeros(0, dtype=numpy.float32)
            if len(sound) < RATE // 4:
                print("  слишком коротко, пропущено")
                continue
            print(f"  {len(sound) / RATE:.1f} с, громкость {float(numpy.abs(sound).max()):.2f}")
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
    parser.add_argument("--free", action="store_true")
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
    phrase_of = {
        button: phrase for button, phrase in reversed(commands)
    }  # the first line of a button is asked for

    engines = []
    if args.sherpa:
        engines += [
            Sherpa(args.sherpa, commands, hints=False),
            Sherpa(args.sherpa, commands, hints=True),
        ]
    if args.vosk:
        engines.append(Vosk(args.vosk, commands))
        if engines[-1].unknown:
            print("Vosk не знает слов:", ", ".join(engines[-1].unknown), "— из команд они выпадут.")
    if not engines:
        parser.error("нужен хотя бы один движок: --sherpa или --vosk")

    if args.wav:
        takes = ((path.stem.rsplit("-", 1)[0], read_wav(path)) for path in args.wav)
    else:
        key = KEYS.get(args.key) or int(args.key, 0)
        asked = (
            iter(lambda: None, 0)
            if args.free
            else [phrase_of[b] for _ in range(args.rounds) for b in phrase_of]
        )
        takes = takes_of_microphone(key, args.device, asked)
    button_of = {plain(phrase): button for button, phrase in commands}

    # engine -> the takes it heard: (what was said, what it took that for, milliseconds)
    heard: dict[str, list] = {engine.name: [] for engine in engines}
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
                button, mark = best(text, commands)
                heard[engine.name].append((said, button, spent))
                sign = " " if said is None else ("+" if button == said else "-")
                taken = f"{button or 'ничего'} ({mark:.2f})"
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
        line = f"{name:17} верно {right} из {len(known)}" if known else f"{name:17}"
        if len(rows) > len(known):
            line += (
                f"; посторонняя речь принята за команду {pressed} раз из {len(rows) - len(known)}"
            )
        print(f"{line}; в среднем {mean:.0f} мс")
        for miss, times in wrong.most_common():
            print(f"    {miss}: {times}")


if __name__ == "__main__":
    main()
