# Наборы для Game Remote / Sets for Game Remote

[Русский](#русский) · [English](#english)

## Русский

Здесь собираются наборы кнопок для игр. Набор — это папка с описанием кнопок и картинками; Game Remote импортирует его как игру. Образец — набор Star Citizen, который идёт с программой: [`src/game_remote/samples/star-citizen`](../src/game_remote/samples/star-citizen).

### Как взять набор

В редакторе Game Remote на ПК нажмите «Каталог наборов» и «Поставить» у нужной игры: программа сама скачает набор и сделает из него игру. Каталог в редакторе есть с версии 0.16.0.

Те же наборы лежат файлами на странице [Sets / Наборы](https://github.com/godsfear/game-remote/releases/tag/panel-sets): скачайте zip нужной игры и нажмите «Импортировать набор» в редакторе. Файлы на этой странице обновляются сами, когда в каталоге появляется или меняется набор; файл `sets.json` там — список наборов, который читает программа.

Набор нажимает клавиши, которые стоят в игре по умолчанию. Если вы их переназначили, поправьте кнопки в редакторе после импорта.

### Как добавить набор

1. Соберите игру в редакторе Game Remote и проверьте кнопки в самой игре. В поле «Описание» напишите строку-другую: для чего набор и что о нём надо знать до установки. Без описания набор в каталог не принимается. Название и описание — простой текст, без адресов сайтов и почты. Набор с описанием называет `"format": 8` и открывается версией 0.16.0 и новее.
2. Нажмите «Экспортировать набор» и укажите язык подписей.
3. Распакуйте zip в новую папку здесь. Имя папки — маленькие латинские буквы, цифры и `-`, например `sets/elite-dangerous`. Оно станет именем файла набора.
4. По желанию добавьте переводы и файл `README.md` с пояснениями (см. ниже).
5. Проверьте набор: `python tools/build_sets.py`. Перед этим один раз выполните `python -m pip install -e .` в корне репозитория.
6. Откройте pull request.

### Что лежит в папке набора

| Файл | Зачем |
| --- | --- |
| `panel.json` | Кнопки, экраны и клавиши. Обязательно с языком подписей: `"language": "en"` |
| `panel.ru.json` и другие | Переводы, по файлу на язык. Необязательно. Формат описан в [руководстве](../docs/guide.md#переводы-в-наборе) |
| картинки | Только те, что набор показывает: обложка, фон, картинки кнопок |
| `README.md` | Ваши пояснения: откуда картинки, для какой версии игры клавиши. Необязательно, в файл набора не попадает |

Других файлов в папке быть не должно.

### Клавиши

- Ставьте клавиши, которые назначены в игре по умолчанию. Если набор рассчитан на другую раскладку, напишите об этом в `README.md` набора.
- Набор нажимает только клавиши и сочетания, которые видны в редакторе; скриптов в нём нет. Макрос — тоже видимый список шагов.
- Набор с макросами обязан называть окно игры (`"window": "Game.exe"`) и формат (`"format": 2`). Макрос работает только в этом окне, а тот, кто импортирует набор, видит имя окна и число макросов. Такой набор открывается версией 0.8.0 и новее.
- Привязку к окну игры (`"window": "Game.exe"`) указывайте, если знаете имя exe: тогда нажатия не попадут в другую программу.
- Клавишу `Pause` программа нажимает с версии 0.15.0. Набор с ней называет `"format": 7` и открывается этой версией и новее.

### Плитка и значки

Набору не нужна картинка для каждой кнопки. Одна плитка и значки программы дают ему вид своей игры:

- `"tile": "tile.jpg"` — картинка, которая лежит под каждой кнопкой: её рамка и фон. Она растягивается по кнопке, поэтому рисуйте её без знака посередине.
- `"sign": "power"` у кнопки — значок из тех, что есть в программе. Их больше трёхсот; имена видны в окне выбора значка в редакторе и в [`index.json`](../src/game_remote/web/shared/signs/index.json).
- `"sign_color"` у панели — цвет значков, а `"sign_glow"` — цвет, которым значок светится, пока кнопка нажата, переключатель включён или макрос идёт. В покое значок не светится.
- Свой значок — PNG или WebP с прозрачным фоном; в `"sign"` он называется как картинка. От него берётся только форма.

Такой набор называет `"format": 3` и открывается версией 0.11.0 и новее. Так собран набор Star Citizen: одна плитка и восемнадцать значков.

Кнопка может занимать больше одной клетки сетки: `"width": 2` или `"height": 2` у кнопки, от 1 до 4. Набор с такой кнопкой называет `"format": 4` и открывается версией 0.12.0 и новее.

### Голос

Кнопки набора можно нажимать голосом; как это устроено, сказано в разделе [«Голос»](../docs/guide.md#голос) руководства.

- `"voice"` у кнопки — команда, записанная так, как она звучит: `"шасси"`. `"reply"` — что программа отвечает вслух; у переключателя есть ещё `"reply_off"`, ответ при выключении. Набор с такими полями называет `"format": 5` и открывается версией 0.13.0 и новее.
- `"voice_on"` и `"voice_off"` у переключателя — команды в одну сторону: «выпустить шасси» и «убрать шасси». Набор с ними называет `"format": 6` и открывается версией 0.14.0 и новее.
- Команду и ответ говорят на своём языке, поэтому в переводе (`panel.ru.json`) они записаны отдельно, по `id` кнопок, и из `panel.json` не берутся. Сейчас программа слышит только русскую речь.
- Голос работает только у панели, привязанной к окну игры: укажите `"window"`, если знаете имя exe.
- Перед отправкой уберите из команд варианты, подобранные под ваш голос при проверке, например `шасси;шоссе`: другому человеку они только мешают.

Редактор пишет `"format"` сам, и всегда номер своей версии, что бы ни было в наборе. Какая версия нужна набору, сказано на странице наборов.

### Картинки

- Присылайте картинки, которые сделали сами или которые разрешено распространять. Источник и лицензию укажите в `README.md` набора.
- Логотипы, иконки и кадры из игры — только если правила издателя разрешают использовать их в фанатских материалах. Дайте ссылку на эти правила.
- Обложка набора — до 100 КБ: она попадает в список наборов, который программа читает целиком. Редактор уменьшает загруженную обложку до 512 пикселей, и обычно она в этот предел укладывается.
- Картинка — PNG, JPEG или WebP до 2 МБ. Редактор сам уменьшает картинки кнопок при загрузке, так что экспортированный набор уже подходит.

### Что проверяется автоматически

При каждом pull request тесты запускают `tools/build_sets.py`. Набор проходит, если программа сама импортирует его на каждом его языке. Это значит:

- `panel.json` верный, в нём указаны язык и описание набора;
- все картинки на месте и действительно картинки, а обложка не больше 100 КБ;
- переводы ссылаются на существующие кнопки и называют все экраны;
- в папке нет лишних файлов, а её имя подходит.

Сообщение об ошибке называет набор и файл, в котором проблема.

## English

Sets of buttons for games are collected here. A set is a folder with the description of the buttons and the pictures; Game Remote imports it as a game. The example is the Star Citizen set that ships with the program: [`src/game_remote/samples/star-citizen`](../src/game_remote/samples/star-citizen).

### How to get a set

In the editor of Game Remote on the PC press "Catalogue of sets" and "Install" next to your game: the program downloads the set by itself and makes a game of it. The editor has the catalogue since version 0.16.0.

The same sets are there as files on the page [Sets / Наборы](https://github.com/godsfear/game-remote/releases/tag/panel-sets): download the zip of your game and press "Import a set" in the editor. The files on that page are updated by themselves when a set is added to the catalogue or changed; the file `sets.json` there is the list of the sets that the program reads.

A set presses the keys the game has by default. If you changed them in the game, change the buttons in the editor after the import.

### How to add a set

1. Build the game in the editor of Game Remote and try the buttons in the game itself. In the field "Description" write a line or two: what the set is for and what to know before installing it. The catalogue takes no set without a description. The name and the description are plain text, without addresses of sites or of mail. A set with a description says `"format": 8` and is read by version 0.16.0 and newer.
2. Press "Export as a set" and say the language of the labels.
3. Unpack the zip into a new folder here. Name the folder with small Latin letters, digits and `-`, for example `sets/elite-dangerous`. It becomes the name of the set's file.
4. Add translations and a `README.md` with notes if you like (see below).
5. Check the set: `python tools/build_sets.py`. Before that, run `python -m pip install -e .` once in the root of the repository.
6. Open a pull request.

### What the folder of a set holds

| File | What for |
| --- | --- |
| `panel.json` | The buttons, the screens and the keys. It must say the language of the labels: `"language": "en"` |
| `panel.ru.json` and others | Translations, one file per language. Optional. The [guide](../docs/guide.en.md#translations-in-a-set) describes the format |
| pictures | Only those the set shows: the cover, the background, the tile, the pictures of the buttons and the icons of your own |
| `README.md` | Your notes: where the pictures come from, which version of the game the keys are for. Optional; it does not go into the file of the set |

The folder holds no other files.

### Keys

- Use the keys the game has by default. If the set is made for another layout, say so in the `README.md` of the set.
- A set presses only the keys and shortcuts that the editor shows; it has no scripts. A macro is a list of steps that can be seen too.
- A set with macros has to name the window of its game (`"window": "Game.exe"`) and its format (`"format": 2`). A macro works only in that window, and whoever imports the set is shown the name of the window and the number of macros. Such a set is read by version 0.8.0 and newer.
- Bind the set to the game's window (`"window": "Game.exe"`) if you know the name of the exe: then a press never lands in another program.
- The program presses the `Pause` key since version 0.15.0. A set with it says `"format": 7` and is read by that version and newer.

### A tile and icons

A set does not need a picture for every button. One tile and the icons of the program give it the look of its game:

- `"tile": "tile.jpg"` is the picture that lies under every button: its frame and its background. It is stretched over the button, so draw it without a sign in the middle.
- `"sign": "power"` on a button is an icon the program ships. There are more than three hundred of them; their names show in the window of the editor where an icon is chosen and in [`index.json`](../src/game_remote/web/shared/signs/index.json).
- `"sign_color"` of the panel is the colour of the icons, and `"sign_glow"` the colour an icon glows in while its button is pressed, its toggle is on or its macro runs. At rest an icon does not glow.
- An icon of your own is a PNG or WebP with a transparent background, named in `"sign"` like a picture. Only its shape is taken.

Such a set says `"format": 3` and is read by version 0.11.0 and newer. The Star Citizen set is built so: one tile and eighteen icons.

A button may take more than one cell of the grid: `"width": 2` or `"height": 2` on a button, from 1 to 4. A set with such a button says `"format": 4` and is read by version 0.12.0 and newer.

### Voice

The buttons of a set can be pressed by voice; the section ["Voice"](../docs/guide.en.md#voice) of the guide tells how it works.

- `"voice"` on a button is its command, written the way it sounds: `"шасси"`. `"reply"` is what the program answers aloud; a toggle has `"reply_off"` too, its answer for turning off. A set with these fields says `"format": 5` and is read by version 0.13.0 and newer.
- `"voice_on"` and `"voice_off"` on a toggle are its one-way commands: "выпустить шасси" and "убрать шасси". A set with them says `"format": 6` and is read by version 0.14.0 and newer.
- A command and an answer are said in their own language, so a translation (`panel.ru.json`) has them apart, by the `id` of the buttons, and they are not taken from `panel.json`. For now the program hears Russian speech only.
- The voice works only for a panel that is bound to the window of its game: name the `"window"` if you know the name of the exe.
- Before you send the set, take out of the commands the ways to say them that were found for your own voice in the check, such as `шасси;шоссе`: to another person they are only in the way.

The editor writes `"format"` by itself, and always the number of its own version, whatever the set holds: a set exported from version 0.12.0 says `"format": 4` and is read by 0.12.0 and newer. The page of sets says which version a set needs.

### Pictures

- Send pictures you made yourself or that may be distributed. Name the source and the licence in the `README.md` of the set.
- Logos, icons and screenshots of a game only if the publisher's rules allow them in fan-made material. Link to those rules.
- The cover of a set is up to 100 KB: it goes into the list of sets, which the program reads as a whole. The editor shrinks an uploaded cover to 512 pixels, and as a rule it fits.
- A picture is a PNG, JPEG or WebP of up to 2 MB. The editor shrinks the pictures of buttons when they are uploaded, so an exported set already fits.

### What is checked automatically

On every pull request the tests run `tools/build_sets.py`. A set passes when the program itself imports it in every language it has. That means:

- `panel.json` is valid and says its language and what the set is for;
- every picture is there and really is a picture, and the cover is up to 100 KB;
- the translations refer to buttons that exist and name every screen;
- the folder holds no other files and has a fitting name.

A failure names the set and the file that is wrong.
