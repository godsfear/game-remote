# Game Remote

**Свои кнопки для каждой игры — на телефоне или планшете**  
**Custom buttons for every game — on your phone or tablet**

[Русский](#русский) · [English](#english)

## Русский

Game Remote превращает телефон или планшет в пульт для игр на Windows. На ПК вы собираете панель кнопок для каждой игры, на телефоне открываете её в браузере. Кнопка «Фары» отправляет в игру клавишу `L`, а кнопка типа «держать» зажимает клавишу, пока палец на экране. Ту же кнопку можно нажать голосом.

<p>
  <img src="docs/img/editor-ru.png" alt="Редактор на ПК" width="68%">
  <img src="docs/img/phone-ru.png" alt="Пульт на телефоне" width="22%">
</p>

- **На телефон ничего не ставится.** Пульт открывается в браузере по QR-коду.
- **Один файл на ПК.** `GameRemote.exe` (40 МБ) запускается двойным щелчком, Python не нужен.
- **Своя панель у каждой игры:** подписи, цвета, значки и картинки, фон, сочетания клавиш, размер и порядок кнопок.
- **Вид игры без графического редактора:** одна плитка под все кнопки и значки из трёх сотен готовых, с поиском по названию.
- **Кнопки «нажать», «держать» и «переключатель»,** можно нажимать несколько сразу. Переключатель светится, пока включено то, что он включает.
- **Макросы:** одно касание нажимает несколько клавиш подряд, с паузами. Макрос работает только в окне своей игры и останавливается вторым касанием.
- **Голос:** кнопку можно нажать, сказав её команду в микрофон ПК, и программа ответит своей фразой: «Шасси» — «Шасси выпущены». Переключателю можно сказать, каким ему быть: «выпустить шасси», «убрать шасси». Программа слушает, только пока зажата клавиша или кнопка на телефоне. Речь распознаётся на вашем ПК, без облака. Пока только по-русски.
- **Экраны:** кнопки одной игры раскладываются по нескольким экранам, на телефоне их переключают вкладки.
- **Наборы:** игру можно сохранить в один файл и поделиться ею, чужой набор — импортировать. У набора могут быть подписи на нескольких языках. Готовые наборы сообщества ставятся прямо из редактора, кнопкой «Каталог наборов»; те же наборы лежат [файлами](https://github.com/godsfear/game-remote/releases/tag/panel-sets). Как добавить свой, написано в папке [sets](sets/README.md).
- **Один активный набор на игру.** Установите альтернативу рядом и нажмите «Сделать активным», чтобы сравнить варианты. Все пульты и голосовые команды переключатся вместе.
- **Привязка к окну игры:** нажатие не попадёт в чат или браузер, а телефон сам открывает панель игры, в окно которой вы переключились.
- **Только ваши устройства:** одноразовый код в QR, свой ключ у каждого телефона, отключение любого из них на ПК.
- Интерфейс на русском и английском.

### Как начать

1. Скачайте [`GameRemote.exe`](https://github.com/godsfear/game-remote/releases/latest/download/GameRemote.exe) — это последняя версия; прежние лежат на странице [Releases](https://github.com/godsfear/game-remote/releases). Запустите его. Файл не подписан, поэтому Windows предупредит. В окне SmartScreen нажмите «Подробнее», затем «Выполнить в любом случае»; в окне «Не удается проверить издателя» нажмите «Запустить».
2. На вопрос брандмауэра Windows разрешите доступ в частных сетях.
3. В браузере откроется страница с QR-кодом. Наведите на него камеру телефона, который подключён к той же Wi-Fi.
4. На телефоне откроется готовая панель Star Citizen. Чтобы собрать свою, нажмите «Добавить игру».

Подробности — в [руководстве](docs/guide.md).

### Что нужно знать

- Программа рассчитана на Windows 10 и 11. Пульт проверен на Android в Chrome; на iOS не проверялся.
- Игры с античитом, который отбрасывает программный ввод, нажатия не видят. Так ведёт себя Undecember. Обходить такую защиту Game Remote не будет.
- Если игра запущена от администратора, Game Remote тоже нужно запустить от администратора.
- Связь между телефоном и ПК не шифруется, и пульт отвечает только устройствам домашней сети. Не пользуйтесь программой в чужой или общественной Wi-Fi.
- Через минуту после запуска и затем раз в сутки программа спрашивает у GitHub номер последней версии и сообщает в редакторе, если вышла новая. Если GitHub не ответил, она спросит ещё раз через час, а дальше всё реже. Проверка отключается галочкой внизу страницы на ПК; если снять её в первую минуту, не уйдёт ни одного запроса.
- Больше программа сама в интернет не обращается и сама ничего не скачивает. Модель для голосовых команд (44 МБ) она скачивает один раз, когда вы нажмёте «Скачать модель». Список наборов и сам набор она берёт у GitHub, только когда вы откроете «Каталог наборов» и нажмёте «Поставить».
- Пока голос включён, микрофон ПК открыт, и Windows показывает это своим значком. Звук вне нажатия клавиши «говорю» не разбирается и не хранится, и с ПК он не уходит никогда.

Как устроена программа и почему: [концепт](CONCEPT.md), [план разработки](PLAN.md), [список изменений](CHANGELOG.md).

## English

Game Remote turns a phone or tablet into a button panel for Windows games. You build a panel for each game on the PC and open it in the phone's browser. A Lights button sends `L` to the game; a hold button keeps its key down while your finger is on the screen. The same button can be pressed by voice.

<p>
  <img src="docs/img/editor-en.png" alt="The editor on the PC" width="68%">
  <img src="docs/img/phone-en.png" alt="The remote on a phone" width="22%">
</p>

- **Nothing to install on the phone.** The remote opens in the browser from a QR code.
- **One file on the PC.** `GameRemote.exe` (40 MB) starts with a double click; no Python needed.
- **A panel per game:** labels, colours, icons and pictures, a background, keyboard shortcuts, the size and the order of the buttons.
- **The look of a game without a graphics editor:** one tile under all the buttons and icons out of three hundred ready ones, with a search by name.
- **Tap, hold and toggle buttons,** several at a time. A toggle is lit while what it switches is on.
- **Macros:** one touch presses several keys one after another, with pauses. A macro works only in the window of its game, and a second touch stops it.
- **Voice:** a button can be pressed by saying its command into the microphone of the PC, and the program answers with a phrase of its own. A toggle can be told what to be: "lower the gear", "raise the gear". The program listens only while a key, or a button on the phone, is held. The speech is recognised on your PC, with no cloud. For now it hears Russian commands only.
- **Screens:** the buttons of one game can be grouped into several screens; tabs on the phone switch between them.
- **Sets:** a game can be saved into one file and shared, and someone else's set imported. A set can carry its labels in several languages. Ready-made sets from the community are installed right from the editor, with the button "Catalogue of sets"; the same sets are there as [files](https://github.com/godsfear/game-remote/releases/tag/panel-sets). The folder [sets](sets/README.md) says how to add yours.
- **One active set per game.** Install another set alongside the first and click “Make active” to compare them. All remotes and voice commands switch together.
- **Bound to the game's window:** a press never lands in a chat or a browser, and the phone opens the panel of the game you switched to by itself.
- **Your devices only:** a one-time code in the QR link, a key per phone, and any of them can be disconnected on the PC.
- English and Russian interface.

### Getting started

1. Download [`GameRemote.exe`](https://github.com/godsfear/game-remote/releases/latest/download/GameRemote.exe): this is the latest version; earlier ones are on the [Releases](https://github.com/godsfear/game-remote/releases) page. Run it. The file is not signed, so Windows warns. In the SmartScreen window choose "More info", then "Run anyway"; in the "The publisher could not be verified" window choose "Run".
2. When Windows Firewall asks, allow access on private networks.
3. A page with a QR code opens in the browser. Point the camera of a phone on the same Wi-Fi at it.
4. The phone shows a ready-made Star Citizen panel. To build your own, press "Add a game".

Details are in the [guide](docs/guide.en.md).

### Good to know

- The program is made for Windows 10 and 11. The remote was checked on Android with Chrome; iOS was not checked.
- Games whose anti-cheat drops synthetic input do not see the presses. Undecember is one. Game Remote will not work around such protection.
- If the game runs as administrator, Game Remote must run as administrator too.
- Traffic between the phone and the PC is not encrypted, and the remote answers only devices of the home network. Do not use the program on someone else's or public Wi-Fi.
- A minute after its start and then once a day the program asks GitHub for the number of the latest version, and the editor tells when a newer one is out. When GitHub does not answer, it asks again in an hour, and then less and less often. The box at the bottom of the page on the PC turns the check off; cleared within the first minute, it stops every request.
- The program sends nothing else to the internet and downloads nothing by itself. The model for voice commands (44 MB) is downloaded once, when you press "Download the model". The list of sets and a set itself it takes from GitHub only when you open "Catalogue of sets" and press "Install".
- While the voice is on, the microphone of the PC is open, and Windows shows that with its own icon. Sound outside the hold of the "talk" key is neither recognised nor kept, and it never leaves the PC.

Design notes, in Russian: [concept](CONCEPT.md), [plan](PLAN.md). [Changelog](CHANGELOG.md).

## Development

Python · FastAPI · Uvicorn · SQLite · Windows `SendInput` · Vosk · PyInstaller

```
python -m pip install -e ".[dev]"
pytest -q
python -m game_remote          # PC page on http://127.0.0.1:8730, phone panel on port 8731
python -m game_remote --fake-input --no-tray   # record key presses instead of sending them
python tools/build_exe.py      # dist/GameRemote.exe
python tools/smoke_test.py dist/GameRemote.exe
node tests/browser/check.js    # both pages in a real browser; needs `npm install --no-save playwright`
node tools/make_screenshots.js # the pictures in this file
python tools/build_sets.py     # checks the sets of the catalogue; with a folder, also packs them into zips
```

The `Sets` workflow packs the sets of the catalogue and puts the zips into the release `panel-sets` whenever the catalogue changes on `main`; the program is not rebuilt for it.

A release is built by the `Release` workflow: push a tag such as `v0.1.0` or start it by hand on the Actions page. It makes a draft release with `GameRemote.exe`; publish the draft on the Releases page.

## License

[MIT](LICENSE)

The icons the program offers for buttons are from [Material Design Icons](https://pictogrammers.com/library/mdi/) by Pictogrammers and come under the Apache License 2.0. They lie in [`src/game_remote/web/shared/signs`](src/game_remote/web/shared/signs) with their licence; the `NOTICE` there says which icons are the program's own.

Speech is recognised by [Vosk](https://alphacephei.com/vosk/) of Alpha Cephei, under the Apache License 2.0; its libraries are in `GameRemote.exe`. The model of Russian speech is theirs too, under the same licence; the program downloads it from [their site](https://alphacephei.com/vosk/models) and does not carry it. The microphone is read with [sounddevice](https://python-sounddevice.readthedocs.io/) and PortAudio, both under the MIT licence.

`GameRemote.exe` is built with these and with other open programs. The link "Licences" at the bottom of the page on the PC shows every one of them with its licence.
