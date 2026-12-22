# Изменения / Changelog

## 0.17.0

У одной игры работает один набор, остальные ждут в редакторе.

- **Один активный набор на игру.** Раньше два набора одной игры стояли рядом: телефон показывал оба, а голосовая команда, которая есть в обоих, не срабатывала, будто сказана дважды. Теперь наборы одной игры считаются её вариантами, и работает один из них: на всех устройствах и для голоса. Остальные видны только в редакторе. Под названием такого набора в списке игр написано «Активен» или «Неактивен» и имя его папки.
- **Как сравнить два набора.** При импорте выберите «Добавить рядом»: прежний набор останется активным. Чтобы попробовать другой, откройте его в редакторе и нажмите «Сделать активным». Вернуться можно той же кнопкой. Выбор хранится на этом ПК и в экспортированный набор не попадает.
- **Что считается одной игрой.** Наборы, привязанные к окну, — те, у которых одно имя программы, без учёта регистра. Наборы без привязки — те, у которых одно название. Имя программы — всё, что ПК знает об окне. Поэтому две разные игры, у которых программа называется одинаково, например `Game.exe`, тоже окажутся вариантами одной игры, и на телефоне будет только активный набор. Редактор пишет об этом под названием набора.
- **Переключение не нажимает лишнего.** Касание или голосовая команда, которые были в пути к прежнему набору, в новом ничего не нажмут, и после возврата к прежнему тоже. Кнопки прежнего набора, которые были удержаны, отпускаются, его макросы останавливаются.
- **Правка одной игры не мешает другой.** Раньше любое сохранение в редакторе отпускало клавиши, удержанные на всех телефонах. Теперь отпускаются только клавиши той игры, которую изменили.
- **Две вкладки редактора.** Редактор записывает, делает активным и удаляет только ту версию набора, которую прочитал. Если набор тем временем изменили в другой вкладке или прямо в файле, редактор спрашивает: оставить свой черновик, загрузить версию с диска или записать поверх неё. Правка, которая не дошла до ПК, когда вкладку закрыли, предлагается снова при следующем открытии редактора в том же браузере.
- **Замена при импорте.** Вопрос «заменить или добавить рядом» называет папку набора, который будет заменён. Если, пока вы отвечали, этот набор изменили, удалили или сделали неактивным, замена отменяется: начните импорт заново.
- **Файл набора не читается.** Пока папка активного набора на месте, а его `panel.json` прочитать нельзя, управление этой игрой ждёт. Другой набор сам его место не займёт. Когда файл вернётся, вернётся и набор.
- **Новая игра** получает название, которого ещё нет: «Новая игра 2» после «Новая игра».

Формат панели прежний, восьмой. Наборы и панели читаются как раньше.

После обновления: если для одной игры у вас уже стояло несколько наборов, активным станет первый по имени папки. Откройте нужный в редакторе и нажмите «Сделать активным». Страницы редактора и пульта, которые были открыты, перезагрузите. Страница пульта от 0.16.0, оставшаяся открытой, переподключится сама, когда список игр изменится в первый раз.

В репозитории появился эксперимент: слежение за головой и взглядом камерой телефона, см. [docs/tracking.md](https://github.com/godsfear/game-remote/blob/main/docs/tracking.md). В программу он не входит, и `GameRemote.exe` о нём ничего не знает.

Обновление: скачайте новый `GameRemote.exe` и запускайте его вместо старого. Игры, кнопки и подключённые устройства остаются на месте. Версии начиная с 0.5.0 сообщат об этом выпуске сами, строкой вверху страницы на ПК.

One game has one set at work, the others wait in the editor.

- **One active set for a game.** Two sets of one game used to stand side by side: the phone showed both, and a voice command that both had did not work, as if said twice. Now the sets of one game are its variants, and one of them works: on every device and for the voice. The others are seen only in the editor. Under the name of such a set the list of games says "Active" or "Inactive" and the name of its folder.
- **How to compare two sets.** On import choose "Add next to it": the set you had stays active. To try the other one, open it in the editor and press "Make active". The same button takes you back. The choice is kept on this PC and does not go into an exported set.
- **What is one game.** Sets bound to a window are those with one name of the program, whatever the case of the letters. Sets without a window are those with one name. The name of the program is all the PC knows of a window. So two different games whose program has the same name, `Game.exe` for one, become variants of one game too, and the phone gets only the active set. The editor says so under the name of the set.
- **A switch presses nothing by mistake.** A touch or a voice command that was on its way to the set before presses nothing in the new one, also after you come back. The buttons of the set before that were held go up, and its macros stop.
- **Editing one game leaves another alone.** Any save in the editor used to let go of the keys held on every phone. Now only the keys of the game that was changed go up.
- **Two tabs of the editor.** The editor writes, makes active and deletes only the version of a set it has read. When the set was changed meanwhile, in another tab or in the file itself, the editor asks: keep your draft, load the version on the disk, or write over it. An edit that did not reach the PC when the tab was closed is offered again the next time the editor is opened in the same browser.
- **Replacing on import.** The question "replace or add next to it" names the folder of the set to be replaced. If that set was changed, deleted or made inactive while you answered, nothing is replaced: start the import again.
- **The file of a set cannot be read.** While the folder of the active set is there and its `panel.json` cannot be read, the game waits. Another set does not take its place by itself. When the file is back, so is the set.
- **A new game** gets a name that is not taken: "New game 2" after "New game".

The format of a panel is the same, the eighth. Sets and panels are read as before.

After the update: if one game had several sets already, the first by the name of the folder becomes active. Open the one you want in the editor and press "Make active". Reload the pages of the editor and of the remote that were open. A page of the remote from 0.16.0 that stayed open reconnects by itself the first time the list of games changes.

The repository has an experiment now: tracking the head and the gaze with the camera of the phone, see [docs/tracking.md](https://github.com/godsfear/game-remote/blob/main/docs/tracking.md). It is not a part of the program, and `GameRemote.exe` knows nothing of it.

Updating: download the new `GameRemote.exe` and start it in place of the old one. Games, buttons and paired devices stay where they are. Versions from 0.5.0 on tell about this release by themselves, in a line at the top of the page on the PC.

## 0.16.0

Готовые наборы ставятся прямо из редактора.

- **Каталог наборов.** Под списком игр появилась кнопка «Каталог наборов». Она открывает окно со списком: обложка, название, описание, языки, число кнопок и размер каждого набора. «Поставить» скачивает набор и делает из него игру; вопросы те же, что при импорте файла, — заменить одноимённую игру или добавить рядом, разрешить ли макросы. Сейчас в каталоге два набора: Star Citizen и X4: Foundations.
- **Что видно до установки.** У набора с макросами сказано, сколько их и в каком окне они нажимают клавиши. Набор, которому нужна более новая версия программы, называет её вместо кнопки. Если игра с таким названием уже есть, список говорит об этом заранее.
- **Описание набора.** Внизу блока «Игра», над кнопкой «Экспортировать набор», есть поле «Описание»: строка-другая о том, для чего набор и что о нём надо знать до установки. Описание уходит вместе с набором, и его видит тот, кто набор выбирает.
- **Что уходит в интернет.** За каталогом программа обращается к GitHub только по двум нажатиям: когда вы открываете окно каталога и когда нажимаете «Поставить». В запросах нет ничего о вас или вашем ПК. Скачанный набор принимается, только если он байт в байт тот, что назван в списке, и проходит ту же проверку, что файл, выбранный руками. Сама программа по-прежнему спрашивает у GitHub только номер последней версии.
- **Если каталог не открылся.** Окно говорит, в чём дело: GitHub не ответил или каталог как раз обновляется, — и даёт ссылку на [страницу наборов](https://github.com/godsfear/game-remote/releases/tag/panel-sets). Прежний путь остаётся: скачать zip и нажать «Импортировать набор».

Описание хранится в файле панели, и его формат стал восьмым. Панели и наборы прежних версий читаются как раньше. Набор с описанием прежние версии не откроют и попросят обновить программу; у наборов каталога описание есть, поэтому оба они теперь требуют версию 0.16.0. Эта версия записывает восьмой формат в каждую панель, которую сохраняет. Панель Star Citizen, поставленную прежней версией, программа не меняет.

Обновление: скачайте новый `GameRemote.exe` и запускайте его вместо старого. Игры, кнопки и подключённые устройства остаются на месте. Версии начиная с 0.5.0 сообщат об этом выпуске сами, строкой вверху страницы на ПК.

Ready-made sets are installed right from the editor.

- **The catalogue of sets.** Under the list of games there is the button "Catalogue of sets". It opens a window with the list: the cover, the name, the description, the languages, the number of buttons and the size of every set. "Install" downloads a set and makes a game of it, with the same questions as an import of a file: whether to replace a game of the same name or to add the set next to it, and whether its macros are welcome. For now the catalogue has two sets, Star Citizen and X4: Foundations.
- **What is seen before a set is installed.** A set with macros says how many they are and in which window they press keys. A set that needs a newer version of the program names it in place of the button. When a game of that name is on the PC already, the list says so beforehand.
- **The description of a set.** At the bottom of the block "Game", above the button "Export as a set", there is the field "Description": a line or two about what the set is for and what to know before installing it. The description goes with the set, and whoever chooses the set sees it.
- **What goes to the internet.** For the catalogue the program goes to GitHub only on two presses: when you open the window of the catalogue and when you press "Install". The requests say nothing about you or your PC. A downloaded set is taken only when it is, byte for byte, the one the list names, and it passes the same check as a file chosen by hand. By itself the program still asks GitHub only for the number of the latest version.
- **When the catalogue does not open.** The window says why: GitHub did not answer, or the catalogue is just being updated; and it links to the [page of sets](https://github.com/godsfear/game-remote/releases/tag/panel-sets). The way as before stays: download a zip and press "Import a set".

The description is kept in the file of a panel, and its format is now the eighth. Panels and sets of earlier versions are read as before. A set with a description is not opened by earlier versions, which ask to update the program; the sets of the catalogue have one, so both of them need version 0.16.0 now. This version writes the eighth format into every panel it saves. A Star Citizen panel installed by an earlier version is not changed.

Updating: download the new `GameRemote.exe` and start it in place of the old one. Games, buttons and paired devices stay where they are. Versions from 0.5.0 on tell about this release by themselves, in a line at the top of the page on the PC.

## 0.15.0

Программа нажимает клавишу `Pause`, а в каталоге появился набор для X4: Foundations.

- **Клавиша `Pause`.** Её можно назначить кнопке или шагу макроса: записать с клавиатуры или выбрать в списке клавиш. Раньше редактор отвечал, что клавиша не поддерживается. Проверено в X4: Foundations, где `Pause` — пауза по умолчанию. Вместе с `Ctrl` настоящая клавиатура посылает другую клавишу, Break; программа посылает `Ctrl` и `Pause`, и такое сочетание в играх не проверялось.
- **Набор X4: Foundations** на странице [Sets / Наборы](https://github.com/godsfear/game-remote/releases/tag/panel-sets): три экрана по шесть кнопок — полёт, меню и камера. Клавиши стоят те, что в игре по умолчанию; у русского перевода есть голосовые команды. Набору нужна эта версия: его кнопка «Пауза» нажимает `Pause`.
- **Клавиша «говорить».** Если ею выбрана `Pause`, нажатие этой клавиши самой программой, для кнопки, не считается началом команды. С остальными клавишами так было и раньше.

Новая клавиша относится к формату файла панели, и он стал седьмым. Панели и наборы прежних версий читаются как раньше. Набор с клавишей `Pause` прежние версии не откроют и попросят обновить программу; эта версия записывает седьмой формат в каждую панель, которую сохраняет.

Обновление: скачайте новый `GameRemote.exe` и запускайте его вместо старого. Игры, кнопки и подключённые устройства остаются на месте. Версии начиная с 0.5.0 сообщат об этом выпуске сами, строкой вверху страницы на ПК.

The program presses the `Pause` key, and the catalogue has a set for X4: Foundations.

- **The `Pause` key.** A button or a step of a macro can have it: record it from the keyboard or choose it in the list of keys. Before, the editor answered that the key is not supported. Tried in X4: Foundations, where `Pause` is the pause by default. With `Ctrl` a real keyboard sends another key, Break; the program sends `Ctrl` and `Pause`, and such a shortcut was not tried in games.
- **The X4: Foundations set** on the page [Sets / Наборы](https://github.com/godsfear/game-remote/releases/tag/panel-sets): three screens of six buttons, flight, menus and camera. The keys are those the game has by default; the Russian translation has voice commands. The set needs this version: its "Pause" button presses `Pause`.
- **The key to talk by.** When it is `Pause`, a press of that key by the program itself, for a button, is not taken for the start of a command. With the other keys it was so before.

The new key belongs to the format of the file of a panel, which is now the seventh. Panels and sets of earlier versions are read as before. A set with the `Pause` key is not opened by earlier versions, which ask to update the program; this version writes the seventh format into every panel it saves.

Updating: download the new `GameRemote.exe` and start it in place of the old one. Games, buttons and paired devices stay where they are. Versions from 0.5.0 on tell about this release by themselves, in a line at the top of the page on the PC.

## 0.14.1

Программа показывает лицензии всего, из чего она собрана.

- **Ссылка «Лицензии»** внизу страницы на ПК, рядом с номером версии. Она открывает страницу, где названа каждая программа, с которой собран `GameRemote.exe`, и приведена её лицензия: Python и его библиотеки, движок речи Vosk, PortAudio, значки. Раньше эти тексты в файл не входили.
- **В exe осталась одна библиотека PortAudio** вместо семи: та, которую программа загружает. Остальные были для других процессоров или собраны с ASIO SDK, у которого свои условия. Файл стал меньше на 0,8 МБ и весит 40 МБ.

Для вас в работе программы ничего не меняется. Файл панели не изменился: наборы, сделанные в 0.14.0, читаются как прежде.

Обновление: скачайте новый `GameRemote.exe` и запускайте его вместо старого. Игры, кнопки и подключённые устройства остаются на месте. Версии начиная с 0.5.0 сообщат об этом выпуске сами, строкой вверху страницы на ПК.

The program shows the licences of everything it is made of.

- **The link "Licences"** at the bottom of the page on the PC, next to the number of the version. It opens a page that names every program `GameRemote.exe` is built with and gives its licence: Python and its libraries, the Vosk engine of speech, PortAudio, the icons. Before, the file did not carry these texts.
- **The exe has one PortAudio library** in place of seven: the one the program loads. The others were for other processors or built with the ASIO SDK, which has terms of its own. The file is 0.8 MB smaller and weighs 40 MB.

Nothing changes in how the program works for you. The file of a panel has not changed: sets made in 0.14.0 are read as before.

Updating: download the new `GameRemote.exe` and start it in place of the old one. Games, buttons and paired devices stay where they are. Versions from 0.5.0 on tell about this release by themselves, in a line at the top of the page on the PC.

## 0.14.0

Переключателю можно сказать, каким ему быть.

- **Команды «включить» и «выключить».** У переключателя в блоке «Голос» появились две команды в одну сторону: «выпустить шасси» и «убрать шасси». Обычная команда по-прежнему переключает, как касание. Раньше обе фразы только переключали, и «убрать шасси» при убранных шасси выпускало их.
- **«Уже сделано».** Если переключатель уже в нужном положении, программа ничего не нажимает и отвечает «Уже сделано»; в режиме сигнала звучит низкий тон. Список нажатий на ПК и телефон с кнопкой «говорить» показывают, что клавиша не нажата. Программа не видит игру и считает свои нажатия: если подсветка кнопки разошлась с игрой, поправьте её долгим касанием на телефоне.
- **Проверка различает команды переключателя.** Попытка, услышанная как эта кнопка, называет фразу и что она делает: «услышано „выключить свет“: выключает». Услышанный вариант дописывается в ту из трёх команд, которую вы выберете.
- **Редактор предупреждает** о фразе, записанной в обе команды, и о фразе, которая стоит и в обычной команде, и в команде в одну сторону. Ошибку записи у переключателя он называет вместе с полем.
- **Образец Star Citizen.** У шасси и фар появились команды в одну сторону: «выпустить шасси», «убрать шасси», «включить свет», «выключить свет». Панель, поставленную прежней версией, программа не меняет: возьмите свежий набор на странице «Sets / Наборы» или впишите команды сами.

Новые команды хранятся в файле панели, и его формат стал шестым. Панели и наборы прежних версий читаются как раньше. Набор с командой «включить» или «выключить» прежние версии не откроют и попросят обновить программу; эта версия записывает шестой формат в каждую панель, которую сохраняет.

Обновление: скачайте новый `GameRemote.exe` и запускайте его вместо старого. Игры, кнопки и подключённые устройства остаются на месте. Версии начиная с 0.5.0 сообщат об этом выпуске сами, строкой вверху страницы на ПК.

A toggle can be told what to be.

- **The commands "turn on" and "turn off".** The block "Voice" of a toggle has two one-way commands now: "выпустить шасси" (lower the gear) and "убрать шасси" (raise it). The usual command switches still, as a touch does. Before, both phrases only switched, and "raise the gear" lowered a gear that was up.
- **"Done already".** When the toggle is so already, the program presses nothing and answers "Уже сделано"; where a sound is chosen for an answer, the low one is made. The list of presses on the PC and a phone with the "talk" button show that no key was pressed. The program does not see the game and counts its own presses: when the light of a button differs from the game, set it right with a long touch on the phone.
- **The check tells the commands of a toggle apart.** A try that was heard as this button names the phrase and what it does. What was heard is added to the one of the three commands you choose.
- **The editor warns** of a phrase written in both commands, and of a phrase that stands in the usual command and in a one-way command too. A command of a toggle that is written wrong is named with its field.
- **The Star Citizen sample.** The landing gear and the lights have one-way commands. A panel installed by an earlier version is not changed: take the fresh set from the page "Sets", or write the commands yourself.

The new commands are kept in the file of a panel, and its format is now the sixth. Panels and sets of earlier versions are read as before. A set with a command "turn on" or "turn off" is not opened by earlier versions, which ask to update the program; this version writes the sixth format into every panel it saves.

Updating: download the new `GameRemote.exe` and start it in place of the old one. Games, buttons and paired devices stay where they are. Versions from 0.5.0 on tell about this release by themselves, in a line at the top of the page on the PC.

## 0.13.0

Кнопки можно нажимать голосом.

- **Голосовые команды.** Скажите команду кнопки в микрофон ПК, и программа нажмёт её клавиши. Голос включается в блоке «Голос» на странице ПК. Речь распознаётся на самом ПК, звук никуда не отправляется. Пока программа слышит только русские команды.
- **Модель скачивается отдельно.** Когда вы включаете голос, программа предлагает скачать модель русской речи: 44 МБ с сайта авторов движка Vosk. Файл принимается, только если совпал с контрольной суммой, записанной в программе. Без вашего нажатия ничего не скачивается.
- **Слушает по нажатию.** Программа слушает, только пока зажата клавиша «говорю» (по умолчанию правый Ctrl, выбирается из восьми) или кнопка «Держите и говорите», которая появилась внизу пульта в телефоне. Говорить нужно в микрофон ПК. Микрофон открыт, пока голос включён; звук вне нажатия не разбирается и не хранится.
- **Только в окне игры.** Голос работает у игры, привязанной к окну, и только пока это окно активно: ослышка не нажмёт клавишу в другой программе.
- **Команда и ответ у кнопки.** В настройках кнопки появился блок «Голос». Пустая команда — это подпись кнопки. Варианты пишутся через «;», необязательная часть — в квадратных скобках: `[выпустить;]шасси`. Редактор предупреждает о команде, которую трудно услышать или легко спутать с другой.
- **Программа отвечает.** На команду она говорит фразу кнопки голосом Windows: «Шасси» — «Шасси выпущены». У переключателя два ответа, при включении и при выключении. Вместо фразы можно выбрать короткий сигнал или тишину, а также устройство, в котором звучит ответ.
- **Проверка команды.** «Проверить голосом» в настройках кнопки показывает, как программа вас слышит: команду говорят несколько раз, и каждая попытка видна в списке, её можно прослушать, а услышанное — одной кнопкой добавить в команду ещё одним вариантом. Клавиши при проверке не нажимаются.
- **Образец Star Citizen** получил русские команды и ответы на двух языках. Панель, поставленную прежней версией, программа не меняет: возьмите свежий набор на странице «Sets / Наборы» или впишите команды сами.

Команды и ответы хранятся в файле панели, и его формат стал пятым. Панели и наборы прежних версий читаются как раньше. Набор, в котором есть команды или ответы, прежние версии не откроют и попросят обновить программу; эта версия записывает пятый формат в каждую панель, которую сохраняет.

`GameRemote.exe` вырос с 25 до 41 МБ: в нём теперь движок распознавания речи.

Обновление: скачайте новый `GameRemote.exe` и запускайте его вместо старого. Игры, кнопки и подключённые устройства остаются на месте. Версии начиная с 0.5.0 сообщат об этом выпуске сами, строкой вверху страницы на ПК.

Buttons can be pressed by voice.

- **Voice commands.** Say the command of a button into the microphone of the PC, and the program presses its keys. The voice is turned on in the block "Voice" on the page of the PC. The speech is recognised on the PC itself; no sound is sent anywhere. For now the program hears Russian commands only.
- **The model is downloaded apart.** When you turn the voice on, the program offers to download the model of Russian speech: 44 MB from the site of the makers of the Vosk engine. The file is accepted only when it matches the checksum written in the program. Nothing is downloaded without your click.
- **It listens while you hold.** The program listens only while the "talk" key is held (the right Ctrl by default, one of eight to choose of) or the "Hold and speak" button that now stands at the bottom of the remote on a phone. The command is said into the microphone of the PC. The microphone is open while the voice is on; sound outside the hold is neither recognised nor kept.
- **Only in the window of the game.** Voice works in a game that is bound to a window, and only while that window is active: a word heard wrong presses no key in another program.
- **A command and an answer of a button.** The settings of a button have a block "Voice". An empty command is the label of the button. Several ways to say it are divided by ";", a part that may be left unsaid stands in square brackets. The editor warns of a command that is hard to hear or easy to take for another.
- **The program answers.** To a command it says the phrase of the button with a voice of Windows. A toggle has two answers, for turning on and for turning off. A short sound or silence can be chosen in place of the phrase, and the device the answer sounds through.
- **Checking a command.** "Check by voice" in the settings of a button shows how the program hears you: the command is said several times, every try is listed and can be played, and what was heard is added to the command as one more way to say it with one button. No key is pressed during the check.
- **The Star Citizen sample** has Russian commands and answers in both languages. A panel installed by an earlier version is not changed: take the fresh set from the page "Sets", or write the commands yourself.

Commands and answers are kept in the file of a panel, and its format is now the fifth. Panels and sets of earlier versions are read as before. A set that has commands or answers is not opened by earlier versions, which ask to update the program; this version writes the fifth format into every panel it saves.

`GameRemote.exe` grew from 25 to 41 MB: the engine that recognises speech is in it now.

Updating: download the new `GameRemote.exe` and start it in place of the old one. Games, buttons and paired devices stay where they are. Versions from 0.5.0 on tell about this release by themselves, in a line at the top of the page on the PC.

## 0.12.1

Телефон может писать на кнопках клавиши, которые они нажимают.

- В настройках телефона (кнопка «⋮») появился пункт «Клавиши на кнопках». Он пишет в углу каждой кнопки её клавиши, например «Alt+N»: панель заодно становится шпаргалкой по раскладке игры. Пункт выключен, пока вы его не включите, и телефон помнит выбор.
- Подпись стоит в левом верхнем углу, правый остаётся метке кнопки. Если клавиши не помещаются, обрезается их начало: последняя клавиша видна всегда.
- Для этого ПК сообщает подключённым телефонам названия клавиш каждой кнопки. Раньше телефон о клавишах не знал ничего. Коды клавиш по-прежнему остаются на ПК, и нажать телефон может только кнопку панели.

Файл панели не изменился: наборы, сделанные в 0.12.0, читаются как прежде.

Обновление: скачайте новый `GameRemote.exe` и запускайте его вместо старого. Игры, кнопки и подключённые устройства остаются на месте. Версии начиная с 0.5.0 сообщат об этом выпуске сами, строкой вверху страницы на ПК.

A phone can write onto the buttons the keys they press.

- The settings of a phone (the "⋮" button) have a new item, "Keys on the buttons". It writes into the corner of every button its keys, for example "Alt+N": the panel becomes a cheat sheet for the bindings of the game as well. The item is off until you turn it on, and the phone remembers the choice.
- The keys stand in the top left corner; the right one stays with the mark of the button. Keys that do not fit lose their beginning: the last key always shows.
- For this the PC tells the paired phones the names of the keys of every button. Before, a phone knew nothing about the keys. The codes of the keys stay on the PC as before, and a phone can press nothing but a button of a panel.

The file of a panel did not change: sets made in 0.12.0 are read as before.

Updating: download the new `GameRemote.exe` and start it in place of the old one. Games, buttons and paired devices stay where they are. Versions from 0.5.0 on tell about this release by themselves, in a line at the top of the page on the PC.

## 0.12.0

Кнопки могут быть разного размера.

- У кнопки появился «Размер»: ширина и высота в клетках сетки, от одной до четырёх. Главное действие можно сделать широкой полосой или большой кнопкой в четыре клетки.
- Кнопки поменьше сами занимают места рядом с большой, чтобы на панели не оставалось дыр там, где без них можно обойтись. Поэтому на телефоне кнопки могут стоять не в том порядке, что в списке; превью в редакторе показывает, как получится.
- Кнопка шире, чем у панели колонок, рисуется во всю ширину панели. Когда телефон повёрнут набок, колонок вдвое больше, а размер кнопки в клетках остаётся тем же.
- Плитка игры растягивается на всю большую кнопку, значок остаётся в её середине. У квадратных кнопок большая кнопка занимает ровно свои клетки вместе с промежутками между ними.

У файла панели новый формат, четвёртый. Панели и наборы прежних версий читаются как раньше. Набор, экспортированный из 0.12.0, откроет только 0.12.0 и новее: более старая версия попросит обновить программу. Готовый набор Star Citizen не изменился и по-прежнему открывается в 0.11.0.

Обновление: скачайте новый `GameRemote.exe` и запускайте его вместо старого. Игры, кнопки и подключённые устройства остаются на месте. Версии начиная с 0.5.0 сообщат об этом выпуске сами, строкой вверху страницы на ПК.

Buttons can be of different sizes.

- A button has a "Size" now: its width and its height in cells of the grid, from one to four. The main action can be a wide bar or a large button of four cells.
- Smaller buttons take the places next to a large one by themselves, so that a panel has no holes where it can do without them. That is why the buttons may stand on the phone in another order than in the list; the preview in the editor shows what comes of it.
- A button wider than the panel has columns is drawn as wide as the panel. On a phone on its side there are twice the columns, and the size of a button in cells stays the same.
- The tile of the game is stretched over the whole of a large button, and the icon stays in its middle. Where the buttons are square, a large one takes exactly its cells and the gaps between them.

The file of a panel has a new format, the fourth. Panels and sets of earlier versions are read as before. A set exported from 0.12.0 is read by 0.12.0 and newer only: an older version asks to be updated. The ready-made Star Citizen set did not change and is still read by 0.11.0.

Updating: download the new `GameRemote.exe` and start it in place of the old one. Games, buttons and paired devices stay where they are. Versions from 0.5.0 on tell about this release by themselves, in a line at the top of the page on the PC.

## 0.11.1

Свечение значка теперь показывает, что кнопка делает, а не украшает все кнопки сразу.

- В 0.11.0 светились все значки игры, а кнопка под пальцем, наоборот, белела и теряла ореол. Теперь в покое значок не светится. Он светится, пока палец на кнопке, а у переключателя и макроса — всё время, пока они включены.
- Кнопка со значком больше не выгорает в белый при нажатии: значок остаётся своего цвета и светится. Белая рамка и лёгкое сжатие под пальцем остались.
- Галочка в настройках игры называется «Свечение при нажатии», под ней сказано, когда значок светится. Игра без этой галочки ведёт себя как раньше: значки не светятся, а кнопка под пальцем становится ярче.
- Готовая панель Star Citizen светится более ярким цветом. Если вы импортировали набор Star Citizen в 0.11.0, в вашей панели остался прежний тёмный цвет, и свечение будет слабым: выберите в настройках игры цвет светлее или импортируйте набор со [страницы наборов](https://github.com/godsfear/game-remote/releases/tag/panel-sets) заново.

Файл панели не изменился: наборы, сделанные в 0.11.0, читаются как прежде.

Обновление: скачайте новый `GameRemote.exe` и запускайте его вместо старого. Игры, кнопки и подключённые устройства остаются на месте. Версии начиная с 0.5.0 сообщат об этом выпуске сами, строкой вверху страницы на ПК.

The glow of an icon now tells what its button does, where it used to adorn every button at once.

- In 0.11.0 every icon of a game glowed, and the button under a finger turned white and lost its glow. Now an icon does not glow at rest. It glows while a finger is on its button, and for as long as a toggle is on or a macro runs.
- A button with an icon no longer burns out to white when it is pressed: the icon keeps its colour and glows. The white frame and the slight squeeze under a finger stay.
- The box in the settings of a game is called "Glow when pressed", and a line under it says when an icon glows. A game without that box behaves as before: its icons do not glow, and a button grows brighter under a finger.
- The ready-made Star Citizen panel glows in a brighter colour. When you imported the Star Citizen set in 0.11.0, your panel has the dark colour it came with, and the glow is faint: choose a lighter colour in the settings of the game, or import the set from the [page of sets](https://github.com/godsfear/game-remote/releases/tag/panel-sets) again.

The file of a panel did not change: sets made in 0.11.0 are read as before.

Updating: download the new `GameRemote.exe` and start it in place of the old one. Games, buttons and paired devices stay where they are. Versions from 0.5.0 on tell about this release by themselves, in a line at the top of the page on the PC.

## 0.11.0

Кнопка собирается из плитки и значка: панель в стиле игры теперь делается без графического редактора.

- У кнопки появился значок. В её настройках «Выбрать значок» открывает окно с тремя сотнями значков по группам: системы, транспорт, навигация, связь, бой и другие. Поиск находит значок по названию на русском и на английском. Значок рисуется поверх цвета кнопки, её картинки или плитки.
- «Свой файл» делает значок из вашей картинки: PNG или WebP с прозрачным фоном. От неё берётся только форма, а прозрачные поля обрезаются, поэтому свой значок выходит того же размера, что и готовые. Картинку без прозрачного фона редактор не примет и скажет почему.
- У игры появилась «Плитка кнопок» — картинка под каждой кнопкой, у которой нет своей, — а рядом цвет значков и их свечение. Одна плитка и значки дают всей панели вид игры. Плитка растягивается по кнопке любой формы. Цвет кнопки под непрозрачной плиткой не виден; редактор об этом напоминает.
- Готовая панель Star Citizen собрана по-новому: одна плитка и восемнадцать значков вместо восемнадцати картинок. Выглядит она как прежде. Её значки стоят в окне выбора отдельной группой «Star Citizen», и их можно брать в любую панель.
- Если панель Star Citizen у вас уже есть, программа её не трогает: она остаётся с картинками и работает как раньше. Новый вид даёт набор `star-citizen.zip` со [страницы наборов](https://github.com/godsfear/game-remote/releases/tag/panel-sets), импортированный с заменой. Прежняя панель при этом переносится в папку `trash`, а свои изменения в ней придётся внести заново.
- Набор с плиткой или значками читает версия 0.11.0 и новее; более старая попросит обновить программу. То же относится к любому набору, экспортированному из 0.11.0.
- Страницы программы больше не зависят от записей о типах файлов в реестре Windows. Если другая программа испортила там запись для `.js`, `.css` или `.svg`, страницы Game Remote могли не открыться.

Готовые значки взяты из Material Design Icons (Pictogrammers), лицензия Apache 2.0.

Обновление: скачайте новый `GameRemote.exe` и запускайте его вместо старого. Игры, кнопки и подключённые устройства остаются на месте. Версии начиная с 0.5.0 сообщат об этом выпуске сами, строкой вверху страницы на ПК.

A button is put together of a tile and an icon: a panel in the look of a game now takes no graphics editor.

- A button has an icon. In its settings "Choose an icon" opens a window with three hundred icons in groups: systems, vehicles, navigation, comms, combat and others. The search finds an icon by its name in Russian and in English. The icon is drawn over the colour of the button, over its picture or over the tile.
- "Own file" makes an icon of your picture: a PNG or WebP with a transparent background. Only its shape is taken, and the transparent margins are cut away, so an icon of your own is as large as the ready ones. A picture without a transparent background is refused, with the reason.
- A game has a "Button tile", a picture under every button that has none of its own, and next to it the colour of the icons and their glow. One tile and icons give the whole panel the look of a game. The tile is stretched over a button of any shape. The colour of a button does not show under a tile that is not transparent; the editor says so.
- The ready-made Star Citizen panel is built anew: one tile and eighteen icons in place of eighteen pictures. It looks as it did. Its icons stand in the window in a group of their own, "Star Citizen", and any panel can use them.
- When you have the Star Citizen panel already, the program leaves it alone: it keeps its pictures and works as before. The new look comes with the set `star-citizen.zip` from the [page of sets](https://github.com/godsfear/game-remote/releases/tag/panel-sets), imported as a replacement. The panel you had goes to the folder `trash`, and the changes you made in it have to be made again.
- A set with a tile or icons is read by version 0.11.0 and newer; an older one asks to be updated. The same goes for any set exported from 0.11.0.
- The pages of the program no longer depend on what the registry of Windows says about the types of files. When another program spoiled the entry for `.js`, `.css` or `.svg` there, the pages of Game Remote could fail to open.

The ready icons are from Material Design Icons (Pictogrammers), under the Apache License 2.0.

Updating: download the new `GameRemote.exe` and start it in place of the old one. Games, buttons and paired devices stay where they are. Versions from 0.5.0 on tell about this release by themselves, in a line at the top of the page on the PC.

## 0.10.1

Исправления к 0.10.0.

- На странице ПК в «Последних нажатиях» длинный текст справа больше не сжимает название кнопки в узкий столбик: он уходит на отдельную строку под названием. Так выглядели отклонённые нажатия и долгое касание переключателя.
- Внизу страницы ПК галочки «Проверять новую версию на GitHub» и «Запускать вместе с Windows» стоят одна под другой, и кнопки рядом с ними снова умещаются в одну строку.
- Макрос, который прервал ПК, теперь виден в «Последних нажатиях» отдельной строкой «макрос прерван» с причиной, например «Окно игры не активно». Раньше причина попадала только в журнал программы.
- Файл панели стал короче: в него пишется только то, что отличается от значений по умолчанию. Панели читаются как прежде, а сохранённые раньше перепишутся в коротком виде при первом изменении.

Обновление: скачайте новый `GameRemote.exe` и запускайте его вместо старого. Игры, кнопки и подключённые устройства остаются на месте. Версии начиная с 0.5.0 сообщат об этом выпуске сами, строкой вверху страницы на ПК.

Fixes for 0.10.0.

- On the PC page a long text on the right of "Recent presses" no longer squeezes the name of the button into a narrow column: it goes to a line of its own under the name. Rejected presses and a long touch on a toggle looked so.
- At the bottom of the PC page the boxes "Check GitHub for a new version" and "Start with Windows" stand one under another, and the buttons next to them fit into one line again.
- A macro the PC stopped now shows in "Recent presses" as a line of its own, "macro stopped", with the reason, for example "The game window is not active". The reason used to go to the log of the program only.
- The panel file got shorter: it holds only what differs from the defaults. Panels are read as before, and those saved earlier are rewritten in the short form at their first change.

Updating: download the new `GameRemote.exe` and start it in place of the old one. Games, buttons and paired devices stay where they are. Versions from 0.5.0 on tell about this release by themselves, in a line at the top of the page on the PC.

## 0.10.0

Автозапуск с Windows и два пояснения там, где программу было легко понять неправильно.

- В редакторе внизу страницы появилась галочка «Запускать вместе с Windows». Когда она стоит, программа при входе в Windows стартует сама и появляется значком в трее, страница в браузере при этом не открывается. Для этого программа записывает одну строку в список автозагрузки вашей учётной записи; снимите галочку — и строка исчезнет. Галочка показывает то, что есть в Windows: если отключить Game Remote в «Диспетчере задач» или в «Параметрах», она тоже снимется. После обновления запустите новый `GameRemote.exe` один раз, и автозапуск переключится на него.
- Автозапуск стартует программу без прав администратора. Если ваша игра идёт от администратора, программу по-прежнему нужно запускать вручную от его имени.
- Долгое касание переключателя меняет только его подсветку и клавишу не нажимает; так было и раньше, но выглядело как сработавшее нажатие. Теперь телефон прямо пишет, что клавиша не нажата, а на странице ПК такое касание стоит в «Последних нажатиях» отдельной строкой.
- Кнопка «Подключить ещё одно устройство» теперь называется «Показать QR-код», а под ней сказано, что этим же кодом можно снова открыть пульт на уже привязанном телефоне. Привязка при этом сохраняется: удалять телефон из списка, чтобы добраться до кода, не нужно.

Обновление: скачайте новый `GameRemote.exe` и запускайте его вместо старого. Игры, кнопки и подключённые устройства остаются на месте. Версии начиная с 0.5.0 сообщат об этом выпуске сами, строкой вверху страницы на ПК.

Start with Windows, and two explanations where the program was easy to misread.

- The editor has a new box at the bottom of the page, "Start with Windows". While it is ticked, the program starts by itself when you sign in to Windows and shows its icon in the tray, without opening the page in the browser. For that the program writes one line into the startup list of your account; clear the box and the line is gone. The box shows what Windows has: when you switch Game Remote off in the Task Manager or in Settings, it is cleared too. After an update run the new `GameRemote.exe` once, and the autostart switches to it.
- The autostart runs the program without administrator rights. When your game runs as administrator, you still have to start the program by hand as administrator.
- A long touch on a toggle changes only its light and presses no key; it was so before, but it looked like a press that worked. Now the phone says in words that no key was pressed, and the PC page lists such a touch in "Recent presses" as a line of its own.
- The button "Connect another device" is now called "Show the QR code", and a line under it says that the same code opens the remote again on a phone that is paired already. The pairing stays: there is no need to remove the phone from the list to get to the code.

Updating: download the new `GameRemote.exe` and start it in place of the old one. Games, buttons and paired devices stay where they are. Versions from 0.5.0 on tell about this release by themselves, in a line at the top of the page on the PC.

## 0.9.0

Телефон может растянуть кнопки на весь свой экран.

- В настройках пульта (кнопка «⋮» на телефоне) появился переключатель «Кнопки на весь экран». Когда он включён, телефон растягивает кнопки по экрану и там, где у игры они квадратные и стоят посередине. Удобно на небольшом экране: кнопки становятся крупнее.
- Настройка своя у каждого телефона и запоминается на нём. Сама игра не меняется: в редакторе и на других устройствах она выглядит как прежде.
- Картинка заполняет растянутую кнопку целиком, поэтому её края могут обрезаться.

Обновление: скачайте новый `GameRemote.exe` и запускайте его вместо старого. Игры, кнопки и подключённые устройства остаются на месте. Версии начиная с 0.5.0 сообщат об этом выпуске сами, строкой вверху страницы на ПК.

A phone can stretch the buttons over its whole screen.

- The settings of the remote (the "⋮" button on the phone) have a new switch, "Buttons fill the screen". When it is on, the phone stretches the buttons over the screen, also where the game has them square and in the middle. It helps on a small screen: the buttons get larger.
- The setting belongs to the phone and is kept there. The game itself does not change: the editor and other devices show it as before.
- A picture fills a stretched button entirely, so its edges may be cut off.

Updating: download the new `GameRemote.exe` and start it in place of the old one. Games, buttons and paired devices stay where they are. Versions from 0.5.0 on tell about this release by themselves, in a line at the top of the page on the PC.

## 0.8.0

Макросы: одно касание нажимает несколько клавиш подряд.

- Новый вид кнопки, «Макрос». Вместо одного сочетания у неё список шагов: в каждом клавиша или сочетание, сколько их держать и сколько ждать перед следующим шагом. Шагов может быть до 20, весь макрос длится не дольше 30 секунд. В редакторе шаги записываются с клавиатуры так же, как сочетание обычной кнопки.
- Пока макрос идёт, его кнопка светится на всех телефонах. Касание светящейся кнопки останавливает макрос.
- Макрос работает только у игры, которой задано окно («Выбрать окно» в настройках игры), и только пока это окно активно. Он прерывается, если вы переключились в другое окно, если телефон потерял связь, заблокирован или страница пульта свёрнута, а также по кнопке «Отпустить все клавиши» на странице ПК. Клавиши при этом отпускаются, а телефон показывает причину.
- О наборе с макросами редактор при импорте сначала спрашивает: он называет число макросов и окно, в котором они нажимают клавиши. Импортируйте такой набор, только если доверяете его автору.
- У файла панели новый формат. Программа записывает его номер в каждую панель и каждый набор, которые сохраняет, поэтому версия 0.7.0 на такие файлы отвечает «обновите программу», а более ранние версии их не читают. Панели прежних версий новая программа читает как раньше. Если собираетесь вернуться на старую версию, заранее скопируйте папку `%LOCALAPPDATA%\GameRemote\panels`.

Обновление: скачайте новый `GameRemote.exe` и запускайте его вместо старого. Игры, кнопки и подключённые устройства остаются на месте. Версии начиная с 0.5.0 сообщат об этом выпуске сами, строкой вверху страницы на ПК.

Macros: one touch presses several keys one after another.

- A new kind of button, "Macro". In place of one shortcut it has a list of steps: each has a key or a shortcut, how long to hold it and how long to wait before the next step. There can be up to 20 steps, and the whole macro takes no longer than 30 seconds. The editor records the steps from the keyboard like the shortcut of a plain button.
- While a macro runs its button is lit on every phone. A touch of the lit button stops the macro.
- A macro works only for a game that has a window set ("Choose a window" in the settings of the game), and only while that window is active. It stops when you switch to another window, when the phone loses the connection, is locked or the page of the remote is left, and when "Release all keys" is pressed on the PC page. Its keys are let go then, and the phone says why.
- About a set with macros the editor asks before it imports it: it names the number of macros and the window they press their keys in. Import such a set only if you trust its author.
- The panel file has a new format. The program writes its number into every panel and every set it saves, so version 0.7.0 answers such files with "update the program", and earlier versions do not read them. The new program reads the panels of earlier versions as before. If you mean to go back to an old version, copy the folder `%LOCALAPPDATA%\GameRemote\panels` first.

Updating: download the new `GameRemote.exe` and start it in place of the old one. Games, buttons and paired devices stay where they are. Versions from 0.5.0 on tell about this release by themselves, in a line at the top of the page on the PC.

## 0.7.0

Телефон сам открывает панель игры, в окно которой вы переключились на ПК.

- Когда на ПК активным становится окно игры, к которой привязана панель, телефон открывает эту панель сам. Он отзывается тремя короткими вибрациями и долю секунды не принимает касания, чтобы палец не нажал кнопку новой панели по ошибке. Телефон, который взяли в руки уже во время игры, открывает её панель сразу. Для этого у игры должно быть задано окно: «Выбрать окно» в настройках игры в редакторе.
- Другую игру на телефоне по-прежнему можно выбрать вручную: она остаётся на экране, пока вы не уйдёте из окна игры и не вернётесь в него.
- Набор, сделанный для более новой версии Game Remote, редактор не импортирует и прямо просит обновить программу. Раньше в таком случае он показывал ошибку проверки файла, из которой этого было не понять. Сообщение появится, когда у наборов сменится формат; версии до 0.6.0 включительно его не знают.

Обновление: скачайте новый `GameRemote.exe` и запускайте его вместо старого. Игры, кнопки и подключённые устройства остаются на месте. Версии 0.5.0 и 0.6.0 сообщат об этом выпуске сами, строкой вверху страницы на ПК.

The phone opens the panel of the game whose window you switched to on the PC.

- When the window of a game that a panel is bound to becomes active on the PC, the phone opens that panel by itself. It answers with three short pulses and takes no touches for a fraction of a second, so that a finger does not press a button of the new panel by mistake. A phone that is taken in hand when the game is running already opens its panel at once. The game needs its window set for that: "Choose a window" in the settings of the game in the editor.
- Another game can still be chosen on the phone by hand: it stays on the screen until you leave the window of the game and come back to it.
- A set made for a newer version of Game Remote is not imported: the editor says plainly that the program has to be updated. It used to show an error of the file check, which did not tell that. The message will show once the format of sets changes; the versions up to 0.6.0 do not know it.

Updating: download the new `GameRemote.exe` and start it in place of the old one. Games, buttons and paired devices stay where they are. Versions 0.5.0 and 0.6.0 tell about this release by themselves, in a line at the top of the page on the PC.

## 0.6.0

Кнопки-переключатели: кнопка показывает, включено или выключено то, что она переключает.

- Новый вид кнопки, «Переключатель»: нажимает клавишу как обычная и после этого светится до следующего нажатия. Подходит для того, что в игре включается и выключается: фары, шасси, режимы полёта. В редакторе задаётся, светится ли кнопка с самого начала. Подсветку помнит ПК: она одинакова на всех телефонах и сбрасывается при перезапуске программы.
- Программа не видит игру и считает только свои нажатия. Если подсветка разошлась с игрой, подержите палец на кнопке около секунды: подсветка сменится, клавиша не нажмётся.
- В наборе Star Citizen переключателями стали «Шасси», «Фары», «VTOL», «Круиз-контроль» и «Coupled». Панель, которая уже стоит на ПК, не меняется: импортируйте `star-citizen.zip` со страницы наборов и выберите «Заменить». Набор с переключателями открывается только этой версией и новее.
- Метки кнопок видны и поверх картинок: кружок у кнопок «держать», рамка нажатой и отклонённой кнопки, рамка выбранной кнопки в предпросмотре редактора. Раньше картинка их закрывала.

Обновление: скачайте новый `GameRemote.exe` и запускайте его вместо старого. Игры, кнопки и подключённые устройства остаются на месте. Версия 0.5.0 сообщит об этом выпуске сама, строкой вверху страницы на ПК.

Toggle buttons: a button shows whether what it switches is on or off.

- A new kind of button, "Toggle": it presses its key like a plain one and is lit after that until the next press. It suits what a game switches on and off: lights, landing gear, flight modes. The editor sets whether the button is lit from the start. The PC remembers the light: it is the same on every phone and is reset when the program is started again.
- The program does not see the game and counts only its own presses. When the light and the game go apart, keep the finger on the button for about a second: the light changes, no key is pressed.
- In the Star Citizen set "Landing gear", "Lights", "VTOL", "Cruise control" and "Coupled" are toggles now. A panel that is already on the PC is not changed: import `star-citizen.zip` from the page of sets and choose "Replace". A set with toggles is read by this version and newer ones only.
- The marks of a button show on top of its picture too: the ring of a hold button, the frame of a pressed and of a rejected button, the frame of the selected button in the preview of the editor. The picture used to cover them.

Updating: download the new `GameRemote.exe` and start it in place of the old one. Games, buttons and paired devices stay where they are. Version 0.5.0 tells about this release by itself, in a line at the top of the page on the PC.

## 0.5.0

Программа сама сообщает о новой версии.

- Редактор сообщает, что вышла новая версия, и даёт ссылку на неё. Для этого программа через минуту после запуска и затем раз в сутки спрашивает у GitHub номер последнего выпуска; сама ничего не скачивает. Если GitHub не ответил, она спросит ещё раз через час, а дальше всё реже. Проверка отключается галочкой «Проверять новую версию на GitHub» внизу страницы на ПК; если снять её в первую минуту, не уйдёт ни одного запроса.
- Настройки сохраняются и тогда, когда их файл в этот момент читает другая программа, например антивирус: раньше смена языка в таком случае заканчивалась ошибкой.
- Руководство переведено на английский: [docs/guide.en.md](https://github.com/godsfear/game-remote/blob/main/docs/guide.en.md).

Обновление: скачайте новый `GameRemote.exe` и запускайте его вместо старого. Игры, кнопки и подключённые устройства остаются на месте. Об этой версии прежние ещё не сообщают; о следующих редактор скажет сам.

The program tells about a new version by itself.

- The editor tells that a newer version is out and links to it. For that the program asks GitHub for the number of the latest release a minute after its start and then once a day; it downloads nothing by itself. When GitHub does not answer, it asks again in an hour, and then less and less often. The box "Check GitHub for a new version" at the bottom of the page on the PC turns the check off; cleared within the first minute, it stops every request.
- Settings are saved also while another program, an antivirus for one, reads their file at that moment: a change of the language used to end in an error then.
- The guide is in English too: [docs/guide.en.md](https://github.com/godsfear/game-remote/blob/main/docs/guide.en.md).

Updating: download the new `GameRemote.exe` and start it in place of the old one. Games, buttons and paired devices stay where they are. The versions before this one do not tell about it yet; the editor will tell about the next ones.

## 0.4.0

Каталог наборов: готовые наборы скачиваются с GitHub, а набор обновляется заменой.

- У готовых наборов появилась страница: [Наборы](https://github.com/godsfear/game-remote/releases/tag/panel-sets). Скачайте zip своей игры и нажмите «Импортировать набор». Как прислать свой набор, описано в [sets/README.md](https://github.com/godsfear/game-remote/blob/main/sets/README.md).
- Импорт набора спрашивает, что делать, если игра с таким названием уже есть: добавить набор рядом или заменить им игру. Заменённая игра переносится в корзину программы.
- После замены телефон и редактор сразу показывают новые картинки, даже если их файлы называются так же, как старые.
- В наборе Star Citizen три экрана по шесть кнопок: к «Взлёт/Посадка» добавились «Полёт» и «Эмоции». Панель, которая уже стоит на ПК, не меняется: чтобы получить новые кнопки, импортируйте `star-citizen.zip` со страницы наборов и выберите «Заменить».

Обновление: скачайте новый `GameRemote.exe` и запускайте его вместо старого. Игры, кнопки и подключённые устройства остаются на месте.

The catalogue of sets: ready-made sets are downloaded from GitHub, and a set is updated by replacing it.

- Ready-made sets have a page: [Sets](https://github.com/godsfear/game-remote/releases/tag/panel-sets). Download the zip of your game and press "Import a set". [sets/README.md](https://github.com/godsfear/game-remote/blob/main/sets/README.md) says how to send your own set.
- An import of a set asks what to do when a game of that name is there already: add the set next to it or replace the game with it. A replaced game is moved to the trash folder of the program.
- After a replacement the phone and the editor show the new pictures at once, also when their files have the names of the old ones.
- The Star Citizen set has three screens of six buttons: "Flight" and "Emotes" joined "Takeoff/Landing". A panel that is already on the PC is not changed: to get the new buttons, import `star-citizen.zip` from the page of sets and choose "Replace".

Updating: download the new `GameRemote.exe` and start it in place of the old one. Games, buttons and paired devices stay where they are.

## 0.3.0

Наборы: игрой теперь можно поделиться.

- «Экспортировать набор» в карточке игры сохраняет её в zip: кнопки, экраны и картинки. «Импортировать набор» под списком игр добавляет игру из такого файла. Своя игра с тем же названием не заменяется.
- У набора могут быть подписи на нескольких языках. При импорте берётся язык редактора или браузера, иначе английский, иначе язык автора. Как добавить перевод, описано в руководстве.
- Файл набора проверяется: программа берёт из него только описание кнопок и картинки и говорит, что не так, если архив повреждён, закрыт паролем или в нём чего-то не хватает.
- Запись сочетания больше не перехватывает ввод: если во время записи перейти в поле подписи или названия, клавиши попадают в текст, а не в сочетание кнопки.
- Сообщения редактора стали точнее: «Не сохранено» пишется только тогда, когда правки действительно не дошли до ПК.

Обновление: скачайте новый `GameRemote.exe` и запускайте его вместо старого. Игры, кнопки и подключённые устройства остаются на месте. Импортированная игра — обычная игра: её открывает и версия 0.2.0.

Sets: a game can now be shared.

- "Export as a set" on the card of a game saves it as a zip: the buttons, the screens and the pictures. "Import a set" under the list of games adds the game of such a file. A game of your own with the same name is not replaced.
- A set can carry its labels in several languages. An import takes the language of the editor or the browser, else English, else the language of the author. The guide says how to add a translation.
- The file of a set is checked: the program takes only the description of the buttons and the pictures from it, and says what is wrong when the zip is damaged, has a password or misses something.
- Recording a shortcut no longer swallows typing: go to the field of a label or a name while it records, and the keys become text, not the shortcut of the button.
- The messages of the editor are more exact: "Not saved" appears only when the edits really did not reach the PC.

Updating: download the new `GameRemote.exe` and start it in place of the old one. Games, buttons and paired devices stay where they are. An imported game is a plain game: version 0.2.0 opens it too.

## 0.2.0

Экраны кнопок: у одной игры теперь может быть несколько наборов кнопок.

- Кнопки игры можно разложить по экранам, до восьми. В редакторе: «Добавить экран» над списком кнопок, у каждого экрана своё название, кнопку можно перенести на другой экран.
- На телефоне под названием игры появляются вкладки. Экран переключается одним касанием, в том числе вторым пальцем, пока первый держит кнопку. Пульт помнит, какой экран был открыт у каждой игры.
- Готовая панель Star Citizen при первом запуске идёт с обложкой и двумя экранами: «Взлёт/Посадка» с шестью кнопками и пустой «Полёт». Панель, которая уже стоит на ПК, не меняется.

Обновление: скачайте новый `GameRemote.exe` и запускайте его вместо старого. Игры, кнопки и подключённые устройства остаются на месте. Игры без экранов открываются и в версии 0.1.0, игры с экранами — только в этой.

Screens: one game can now have several sets of buttons.

- The buttons of a game can be grouped into screens, up to eight. In the editor: "Add a screen" above the list of buttons, every screen has its own name, and a button can be moved to another screen.
- On the phone, tabs appear under the game's name. One touch switches the screen, also with a second finger while the first one holds a button. The phone remembers the screen it showed for every game.
- On the first start the ready-made Star Citizen panel comes with a cover and two screens: "Takeoff/Landing" with the six buttons and an empty "Flight". A panel that is already on the PC is not changed.

Updating: download the new `GameRemote.exe` and start it in place of the old one. Games, buttons and paired devices stay where they are. Games without screens still open in version 0.1.0; games with screens need this one.

## 0.1.0

Первая версия. Телефон или планшет становится пультом для игр на Windows: кнопки собираются на ПК, нажимаются в браузере телефона.

- Один файл `GameRemote.exe`, Python ставить не нужно. На телефон ничего не ставится.
- Редактор на ПК: игры и кнопки, запись сочетания с клавиатуры, цвета и картинки, обложки игр, порядок кнопок и число колонок, предпросмотр. Изменения сохраняются сами и сразу видны на телефоне.
- Фон панели и квадратные кнопки: панель можно собрать из своих картинок.
- Готовая панель Star Citizen с шестью кнопками при первом запуске.
- Кнопки «нажать» и «держать», несколько пальцев одновременно.
- Подключение по QR-коду с одноразовым кодом. У каждого устройства свой ключ; устройство можно переименовать и отключить на ПК.
- Привязка панели к окну игры: нажатия не попадают в другие программы. Зажатые клавиши отпускаются при обрыве связи и при смене активного окна.
- На пульте: полный экран, вибрация, значок для главного экрана, задержка до ПК, объяснение при потере связи.
- Русский и английский интерфейс, один язык можно задать для всех устройств.

Известные ограничения:

- Игры с античитом, который отбрасывает программный ввод, нажатия не видят. Проверено на Undecember. Обходить такую защиту программа не будет.
- Если игра запущена от администратора, Game Remote тоже нужно запускать от администратора.
- Файл не подписан: SmartScreen предупреждает при первом запуске.
- Связь между телефоном и ПК не шифруется. Программа рассчитана на домашнюю сеть.
- Проверено на Android и Chrome. На iOS не проверялось.

First release. A phone or tablet becomes a button panel for Windows games: build the buttons on the PC, press them in the phone's browser.

- A single `GameRemote.exe`, no Python needed. Nothing to install on the phone.
- An editor on the PC: games and buttons, shortcuts recorded from the keyboard, colours and pictures, game covers, button order and column count, a live preview. Changes are saved by themselves and reach the phone at once.
- A background picture and square buttons: a panel can be built from your own artwork.
- A ready-made Star Citizen panel with six buttons on the first start.
- Tap and hold buttons, several fingers at a time.
- Pairing by a QR code with a one-time code. Every device has its own key and can be renamed or disconnected on the PC.
- A panel can be bound to the game's window, so presses never land in another program. Held keys are released when the connection drops or another window becomes active.
- On the phone: full screen, vibration, a home screen icon, the delay to the PC, help when the connection is lost.
- English and Russian; one language can be set for all devices.

Known limitations:

- Games whose anti-cheat drops synthetic input do not see the presses. Checked with Undecember. The program will not work around such protection.
- If the game runs as administrator, Game Remote must run as administrator too.
- The file is not signed: SmartScreen warns on the first start.
- Traffic between the phone and the PC is not encrypted. The program is made for a home network.
- Checked on Android with Chrome. Not checked on iOS.
