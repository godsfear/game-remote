# Game Remote guide

[Русская версия](guide.md)

Game Remote is one file, `GameRemote.exe`, on a Windows PC and a page in the browser of a phone. On the PC you build a panel of buttons for each game, on the phone you press them, and the program sends the keys to the game.

## Where to get the exe

The ready `GameRemote.exe` is on the [Releases](https://github.com/godsfear/game-remote/releases) page. Next to it is the file `GameRemote.exe.sha256` with its checksum.

CI builds the exe of the latest commit: on the page of the repository open **Actions**, choose the latest **CI** run and download the **GameRemote** artifact at the bottom. It is a zip with one file.

To build it yourself on Windows:

```
python -m pip install -e ".[dev]"
python tools/build_exe.py
python tools/smoke_test.py dist/GameRemote.exe
```

## First start

1. Start `GameRemote.exe` with a double click. The file is not signed, so Windows warns with one of two windows:
   - "Windows protected your PC" (SmartScreen): press "More info", then "Run anyway".
   - "The publisher could not be verified. Are you sure you want to run this software?": press "Run". To stop the window from appearing at every start, clear the box "Always ask before opening this file".

   The checksum tells that the file is the right one: run `certutil -hashfile GameRemote.exe SHA256` in its folder and compare the result with the file `GameRemote.exe.sha256` of the release.
2. Windows asks about the firewall. Allow access on **private** networks, or the phone will not see the PC.
3. An icon appears in the tray, and the browser opens the Game Remote page with a QR code.
4. Point the camera of the phone at the QR code. The phone must be on the same Wi-Fi. The ready-made Star Citizen panel opens, three screens of six buttons, and the phone appears on the PC page in the list "Phones and tablets".
5. Open Notepad and press "Lights" on the phone: an `l` appears in Notepad. The page on the PC shows the recent presses.

The ready-made Star Citizen panel presses these keys:

| Screen | Button | Keys |
| --- | --- | --- |
| Takeoff/Landing | Flight Ready | right Alt + R |
| | ATC | left Alt + N |
| | Landing gear | N, toggle |
| | Lights | L, toggle |
| | VTOL | K, toggle |
| | Map | F2 |
| Flight | SCM ↔ NAV | B, hold |
| | Cruise control | left Alt + C, toggle |
| | Coupled ↔ Decoupled | C, toggle |
| | Scan | V |
| | Radar ping | Tab, hold |
| | Camera | F4 |
| Emotes | Wave | right Ctrl + F9 |
| | Salute | right Ctrl + F10 |
| | Sit | right Ctrl + F11 |
| | Clap | right Ctrl + O |
| | Laugh | right Ctrl + B |
| | Dance | right Ctrl + Y |

The buttons marked "hold" keep the key down while the finger is on the button. The buttons marked "toggle" are lit while what they switch is on; "Landing gear" and "Coupled" are lit from the start, because a ship appears with its gear down and coupled. Compare the keys with the settings of the game: where they differ or are not set there, change them in the editor or set them in the game. The panel is not tied to the window of the game, so the first check in Notepad works; the card of the game ties it. Its buttons have answers for voice commands, and Russian commands in the Russian labels: the section [Voice](#voice) tells how to turn them on. The panel is installed once: when it is deleted, it does not come back. Game Remote is not affiliated with the developers of Star Citizen.

## The remote on the phone

The "⋮" button in the top right corner opens the settings of this device: "Full screen" hides the address bar of the browser, "Buttons fill the screen" stretches the buttons over the screen of this phone, also where the game has them square, "Keys on the buttons" writes into the corner of every button the keys it presses, "Vibration on touch" turns the feedback on and off. The same place shows how many milliseconds a signal takes to the PC and back. An accepted press gives one short buzz, a rejected one gives two, and the reason appears at the bottom.

When a game has several screens of buttons, tabs appear under its name: a touch of a tab shows the other buttons at once. The remote remembers which screen was open for each game. When the screen changes, the buttons you were holding are released.

A toggle button presses its key when you lift the finger, and is lit after that: a green frame and a lamp in the corner. The next press puts it out. The PC remembers the light, so it is the same on every device and is not lost when the phone connects again; after the program is started again it is back at its start state. The program does not see the game, it counts only its own presses: when you switch something from the keyboard or the game resets a mode by itself, the light and the game go apart. Then keep the finger on the button for about a second: the light changes and no key is pressed. The phone answers with one long pulse.

To open the remote with one tap, add the page to the home screen from the menu of the browser: it has its own icon. The page is served over plain `http`, so Android makes a shortcut, not a separate app: the remote opens in a browser tab, and full screen is turned on with the button in the settings.

When the connection to the PC is lost for more than a few seconds, the remote says what to check and reconnects by itself as soon as the connection is back: also after the screen was locked and after the phone returned to the Wi-Fi.

## The editor

The page on the PC is the editor. The list of games is on the left, the buttons of the chosen game are in the middle, the preview is on the right: the same code draws it as the remote on the phone.

1. Press "Add a game" and type its name.
2. Press "Add a button", type the label, then press "Record" and press the key or the shortcut on the keyboard. Shortcuts that the browser keeps for itself (`Ctrl+W`, `Alt+Tab`) are set in the block "Choose by hand".
3. Choose what a touch does, "Tap", "Hold", "Toggle" or "Macro", then the colour of the button and, if you like, a picture. PNG, JPEG and WebP work; the editor makes a large picture smaller. The label stays visible on top of the picture. A button can have an icon too: "Choose an icon" opens a window with the icons of the program, more than three hundred, with a search by name. "Own file" takes a PNG or WebP with a transparent background: only its shape is kept, and the transparent margins around it are cut away.
4. The arrows or dragging in the list change the order of the buttons, the "−" and "+" buttons change the number of columns. A button can take several cells of the grid: "Size" in its settings sets its width and its height, from one to four cells. Smaller buttons fill the places next to a large one by themselves, so on the phone they may stand in another order than in the list: the preview shows what comes of it.
5. When there are many buttons, put them on screens: "Add a screen" above the list of buttons. The tabs switch the screen, the field under them renames the current screen, a new button lands on the open screen. The field "Screen" in the settings of a button moves it to another screen. "Delete the screen" deletes the screen with its buttons. There can be up to eight screens.

"Macro" presses several keys one after another at one touch. In place of the one shortcut such a button has a list of steps: click a step and record its keys like those of any button. A step can say for how many milliseconds its keys are held and how long to wait before the next step. There can be up to 20 steps, and the whole macro takes no longer than 30 seconds. While a macro runs its button on the phone is lit; a second touch stops it. A macro works only for a game that has a window set, and only while that window is active: when you switch to another window or the phone loses the connection, the macro stops and its keys are let go. There are two more ways to stop a macro quickly: lock the phone or leave the page of the remote, or press "Release all keys" on the PC page.

A game can have a cover: it shows in the list of games on the phone. "Background on the phone" puts a picture under the buttons. "Button tile" is a picture under every button that has none of its own; the colour of the icons and the colour an icon glows in while its button is pressed or on are set next to it. One tile and icons give the whole panel the look of a game: the ready-made Star Citizen panel is built so. The colour of a button does not show under a tile that is not transparent. The switch "Buttons" chooses their shape: "Fill the screen" stretches the buttons over the grid, "Square" puts square buttons in the middle of the screen, and the background shows around them. The window of the game is set in the same place: start the game, press "Choose a window" and choose it in the list of open windows. After that the buttons work only while a window of this program is active, and a press does not land in a chat or a browser. The phone opens such a game by itself when you switch to its window on the PC: it answers with three short pulses and takes no touches for a fraction of a second, so that a finger does not press a button of the new panel by mistake. Another game can still be chosen on the phone by hand, and it stays on the screen until the window on the PC changes again. Without that, the keys go to whatever window is active. The language is chosen at the bottom of the page. In the "Auto" mode the editor and every phone use the language of their own browser, and a chosen language becomes the language of all devices.

There is nothing to save: changes are written by themselves, and a panel that is open on a phone updates at once. A deleted game is not erased, it is moved to `%LOCALAPPDATA%\GameRemote\trash`.

When a new version is out, the line "Game Remote … is out" appears at the top of the page with a link to the page of the release: download the new `GameRemote.exe` there and start it in place of the old one. The program itself downloads nothing. To learn about the version, it asks GitHub for the number of the latest release a minute after its start and then once a day; this is the only request it sends to the internet by itself, and it says nothing about you or your PC but the network address any site sees. When GitHub does not answer, it asks again in an hour, and then less and less often. The box "Check GitHub for a new version" at the bottom of the page turns the check off. The first request waits a minute for this reason: clear the box right after the first start, and the program never asks GitHub.

The box "Start with Windows" in the same place turns the autostart on: when you sign in to Windows the program starts by itself and shows its icon in the tray, without opening the page in the browser. For that the program writes one line into the startup list of your account; clear the box and the line is gone. When you switch Game Remote off in the startup list of Windows itself (in the Task Manager or in Settings), the box is cleared too; tick it again, and the autostart is on. When you downloaded a new `GameRemote.exe` or moved the file, run it once: the autostart switches to that copy. Windows starts the program this way without administrator rights: when your game runs as administrator, you still have to start the program by hand as administrator.

To quit: the tray icon → "Quit", or the button "Quit Game Remote" at the bottom of the page on the PC. Starting the exe again opens the page of the program that is already running.

When the game runs as administrator, Game Remote must run as administrator too (right click → "Run as administrator"). Otherwise Windows drops the presses, and the phone says why. Such programs are marked "runs as administrator" in the list of windows.

When the window of another program becomes active while a button is held, the keys that are down are released by themselves.

## Voice

A button of a panel can be pressed by voice: say its command into the microphone of the PC, and the program presses the keys of the button and answers aloud. Voice is one more way to press a button that is already made: the window of the game, toggles and macros work as they do for a touch on the phone. The speech is recognised on your PC; no sound is sent anywhere.

### Turning it on

1. In the block "Voice" on the page of the PC tick "Press buttons by voice".
2. Press "Download the model". The model of Russian speech weighs 44 MB. The program takes it from the site of the makers of the Vosk engine (`alphacephei.com`) and accepts it only when the file matches the checksum written in the program itself. The model goes to `%LOCALAPPDATA%\GameRemote\voice` and is downloaded once.
3. Bind the game to a window: "Choose a window" in the card of the game. Voice works only in a game that is bound to a window, and only while that window is active: a word heard wrong must not press a key in another program. Notepad will do for a first try.

The same block chooses the microphone and the "talk" key, and the line "Heard" shows what the program heard last and which button it pressed.

### How to speak

The program listens only while the "talk" key is held, or the "Hold and speak" button of the remote on a phone. Hold it, say the command, let it go.

- **The key** is the right Ctrl by default; the block "Voice" offers eight, the side buttons of a mouse among them. The program only asks Windows whether the key is down and does not take it away: the game gets the key too, so choose one the game does not use.
- **The button on the phone** appears at the bottom of the remote while the PC is ready to listen. The command is still said into the microphone of the PC: a phone is no microphone. When a command pressed nothing, the remote shows why.
- A command has to be said whole and alone. Words before or after it make the phrase ordinary talk, and the program presses nothing.
- Outside the window of a game the program is silent: there the "talk" key is a key like any other.

### The command of a button

The settings of a button have a block "Voice". An empty command is the label of the button. Write a command of your own the way it sounds.

- Several ways to say it are divided by ";": `свет;фары` — either word presses the button.
- A part in square brackets may be left unsaid: `[быстрое;]сканирование` stands for "сканирование" and "быстрое сканирование".

A toggle has three commands. The usual one switches it, as a touch does: "шасси" lowers the gear that is up and raises the gear that is down. The other two, "Command 'turn on'" and "Command 'turn off'", work one way only: "выпустить шасси" and "убрать шасси". When the gear is down already, the program answers "выпустить шасси" with "Уже сделано" ("done already") and presses nothing. Both may be left empty. The program does not see the game and counts its own presses: when the light of the button differs from the game, set it right first with a long touch on the phone.

While you write a command, the editor warns under the field of what makes it hard to hear: a number written in figures, letters of two alphabets in one phrase, a command of one or two letters, a command that is a common word of talk, the same command or one much like it at another button. When the model is there, it also names a word the engine does not know: such a command is never heard and has to be replaced.

Accuracy comes from choosing the commands. Short words and phrases that are not like one another are heard best.

### Checking a command

"Check by voice" under the command shows how the program hears you. Say the command several times, holding the "talk" key or the button on a phone. Every try is listed: heard as this button, as another one, or as no command at all; what the model takes the words for without the list of commands; a warning when the try was very quiet. "Play" plays what the microphone recorded.

When a try was heard wrong, "Add "…" to the command" writes what was heard as one more way to say it: `шасси` becomes `шасси;шоссе`. It is an ordinary part of the command: it shows in the field, it can be erased, and it travels with the set when you share it.

For a toggle with the commands "turn on" and "turn off" a try that was heard as this button names the command too: "heard as 'выключить свет': turns off". Look at that line: "включить свет" heard for "выключить свет" is this button as well, but not the command you said. A toggle has three "Add" buttons, one for each command: the new way to say it goes into the command you were saying.

While the check goes on no key is pressed and the program does not answer aloud, and the game need not run: the command is matched with all the commands of that panel in whatever window. The sound of the tries is kept in memory only and is erased when the check ends. The check ends with "End the check", with another button chosen, with the page closed — or by itself after three minutes without a try.

### The answer of the program

When a button was pressed by voice, the program answers. In the block "Voice" of a button this is the field "The answer of the program". A toggle has two answers, for turning on and for turning off: "Gear down" and "Gear up". Of several answers divided by ";" the program says one at random. An empty answer is the label of the button.

What exactly sounds is chosen in the block "Voice" on the page of the PC:

- **Says the phrase of the button**, with a voice built into Windows. A Russian phrase is said by a Russian voice, anything else by an English one; when Windows has no voice of that language, a tone sounds instead.
- **A short sound:** a high one when the button was pressed, a low one when it was not.
- **None.**

"Where the answer sounds" chooses the output device: the headphones and not the speakers, for one. When the chosen device is off, the answer goes where Windows plays sound by default, and back to the device as soon as it is on.

When a command pressed nothing, the program says so in Russian: that the command was not understood, or that the press did not work. When you hold the "talk" key, it stops talking in the middle of a word.

### Good to know

- The microphone is open all the while the voice is on, and Windows shows it with its own sign. Sound outside the hold of the key is neither recognised nor kept, but for a quarter of a second before the hold: without it the beginning of a command would be cut off.
- For now the program hears Russian commands only. Answers can be in Russian and in English.
- A "hold" button is pressed briefly by voice, like a quick touch. A command said again stops a macro that runs.
- The answer of a toggle rests on the count of the program itself: it does not see the game. When the light and the game went apart, set the light right with a long touch on the phone, as before.
- A microphone or a headset that is turned on after the program started is found by the program itself.
- With the engine of the voice `GameRemote.exe` weighs about 40 MB.

The ready-made Star Citizen panel has Russian commands and answers in both languages. They are in the Russian labels of the set, so they come when the panel is installed in Russian; in the English panel only the answers are written, for the day the program hears English. The landing gear and the lights have one-way commands too: "выпустить шасси" and "убрать шасси", "включить свет" and "выключить свет". To use them, turn the voice on and bind the panel to the window of the game. A panel installed by an earlier version is not changed: take the fresh set from the page [Sets](https://github.com/godsfear/game-remote/releases/tag/panel-sets) and import it in place of the old one, or write the commands yourself.

## The panel file

The editor keeps every game in a folder inside `%LOCALAPPDATA%\GameRemote\panels`: the file `panel.json` and the pictures of the buttons. The button "Open the panels folder" at the bottom of the page opens it in Explorer. The folder can be copied to another PC, and the file can be edited by hand. The name of the folder: Latin letters, digits, `-` and `_`.

The program reads the files again by itself: save `panel.json`, and the panel on the phone and in the editor updates in about a second. When the file has a mistake, the editor shows where, and the other panels keep working.

An example, `panels\x4\panel.json`:

```json
{
  "name": "X4: Foundations",
  "columns": 3,
  "window": "X4.exe",
  "buttons": [
    { "id": "map", "label": "Map", "keys": "KeyM" },
    { "id": "radio", "label": "Comms", "keys": "ControlLeft+KeyR", "color": "#2b5fd9" },
    { "id": "boost", "label": "Boost", "keys": "Tab", "type": "hold", "color": "#2f9e62" },
    { "id": "stop", "label": "Stop", "keys": "Backspace", "image": "stop.png" }
  ]
}
```

| Field | What it means |
| --- | --- |
| `name` | The name of the panel, shown on the phone |
| `about` | Optional. The description of the panel as a set, up to 200 characters: what the set is for and what to know before installing it. In the editor it is the field "Description". A file written by hand that has a description has to say `"format": 8` |
| `columns` | The number of columns in portrait, from 1 to 8. 3 by default. Landscape fits twice as many |
| `window` | Optional. The name of the exe of the game; the editor chooses it from the open windows. When it is set, presses are rejected while a window of another program is active, and the phone opens this panel by itself when the window of the game becomes active |
| `format` | The number of the file's format. The program writes it itself, there is no need to change it. A file with a number larger than the program knows was made by a newer version: the program does not read it and asks to be updated |
| `buttons` | The buttons in the order they have on the screen |
| `id` | The name of the button inside the panel: Latin letters, digits, `-` and `_`. It is not repeated |
| `label` | The label, up to 40 characters |
| `keys` | A key, or a shortcut joined with `+`. The modifiers are pressed first. A macro has no such field: the keys are in its steps. A file written by hand that has the `Pause` key has to say `"format": 7` |
| `type` | `tap` is a short press (the default). `hold` keeps the key down while the finger is on the button. `toggle` is a short press after which the button is lit until the next press. `macro` presses the keys of several steps one after another at one touch |
| `on` | For `toggle` only: `true` when the button is lit from the start. `false` by default |
| `steps` | For `macro` only: the steps, from one to twenty, in the order they are pressed: `"steps": [{ "keys": "AltLeft+KeyN", "wait": 500 }, { "keys": "Enter" }]`. In a step `keys` is a key or a shortcut, `hold` says for how many milliseconds the keys are held (without it the press is short), `wait` how many milliseconds to wait before the next step; both numbers go up to 5000. The whole macro takes no longer than 30 seconds. In a file written by hand a macro needs `"format": 2` next to it |
| `color` | The colour of the background as `#rrggbb` |
| `image` | The name of a PNG, JPEG or WebP file in the folder of the panel. The picture covers the whole button |
| `sign` | The icon of the button: the name of an icon of the program, for example `power`, or the name of a PNG or WebP file in the folder of the panel. Only the shape of the icon is taken, the panel gives the colour. The names of the icons show in the window of the editor where one is chosen and in [`index.json`](../src/game_remote/web/shared/signs/index.json). In a file written by hand an icon, a tile or a colour of the icons needs `"format": 3` next to it |
| `cover` | A field of the panel, not of a button. The cover of the game: the name of a file in the folder of the panel |
| `background` | A field of the panel. The background under the buttons on the phone: the name of a file in the folder of the panel |
| `tile` | A field of the panel. The tile: a picture under every button that has none of its own (`image`). The name of a file in the folder of the panel; the tile is stretched over the whole button |
| `sign_color` | A field of the panel. The colour of the icons as `#rrggbb`. Without it the icons are white |
| `sign_glow` | A field of the panel. The colour an icon glows in while a finger is on its button, its toggle is on or its macro runs. Without it the icons do not glow |
| `shape` | A field of the panel. `fill` stretches the buttons over the whole screen (the default). `square` puts square buttons in the middle of the screen, and all of them fit without scrolling |
| `screens` | A field of the panel, optional. The names of the screens, from one to eight, each up to 24 characters: `"screens": ["Flight", "Combat"]`. Without it all buttons are on one screen |
| `screen` | A field of a button. The number of its screen in the list `screens`, counted from zero. 0 by default, which is the first screen |
| `width`, `height` | Fields of a button. How many cells of the grid the button takes across and down, from 1 to 4. 1 by default. A button wider than the panel has columns is drawn as wide as the panel. A file written by hand that has such a button says `"format": 4`: that is a field of the panel, not of the button |

Keys are written as the codes of the physical keys, as in a browser (`KeyboardEvent.code`), so they do not depend on the keyboard layout:

- letters and digits: `KeyA` … `KeyZ`, `Digit0` … `Digit9`;
- modifiers: `ControlLeft`, `ControlRight`, `ShiftLeft`, `ShiftRight`, `AltLeft`, `AltRight`;
- `F1` … `F24`, `Escape`, `Tab`, `Space`, `Enter`, `Backspace`, `CapsLock`;
- `ArrowUp`, `ArrowDown`, `ArrowLeft`, `ArrowRight`, `Home`, `End`, `PageUp`, `PageDown`, `Insert`, `Delete`;
- signs: `Minus`, `Equal`, `BracketLeft`, `BracketRight`, `Semicolon`, `Quote`, `Backquote`, `Backslash`, `Comma`, `Period`, `Slash`;
- the numeric pad: `Numpad0` … `Numpad9`, `NumpadAdd`, `NumpadSubtract`, `NumpadMultiply`, `NumpadDivide`, `NumpadDecimal`, `NumpadEnter`.

The full list is in [`src/game_remote/input/keys.py`](../src/game_remote/input/keys.py).

## Sets: how to share a game

A set is a game in one zip file: its buttons, screens and pictures. It can be shared with another player, or it can carry a game to another PC.

- **Export.** Choose the game and, in the field "Description" at the bottom of its card, write a line or two: what the set is for and what to know before installing it. The description goes with the set, and whoever chooses the set sees it. Then press "Export as a set" under that field. The editor asks which language the labels of the game are in, and offers the language of its own interface. The browser saves a file named after the folder of the game, for example `star-citizen.zip`.
- **Import.** Press "Import a set" under the list of games and choose the zip. The set becomes a new game; from then on it can be changed like your own. When a game of that name is there already, the editor asks whether to add the set next to it or to replace the game with it. A replaced game is not erased, it is moved to `%LOCALAPPDATA%\GameRemote\trash`; the set takes its place, so the phones keep showing the same game. A set made for a newer version of Game Remote is not imported: the editor asks to update the program. About a set with macros the editor asks first: it names the number of macros and the window they press their keys in.

A set holds only names, pictures and shortcuts. Before you play, look in the editor at the keys the buttons of someone else's set press: in your game they may be set differently.

The program checks the file at import and says what is wrong with it: it is not a zip, the zip is damaged or has a password, `panel.json` has a mistake, a picture is missing, the file is too large. A picture of a set can be up to 2 MB, the whole file up to 50 MB.

### Comparing two sets for one game

When importing, choose “Add next to it” to keep both versions. The first set stays active. The list of games in the editor shows the status and folder name of each alternative. Opening a set to edit it leaves the active set on the phone.

To try another set, select it in the editor and click **“Make active”**. All devices showing that game switch together. Game Remote releases the keys held by the previous set and stops its macros. While the game window is active, only the new set supplies voice commands. Use the same button to switch back. The choice stays on this PC and is left out of exported files.

Sets bound to the same executable belong to one game, even if the names differ in case, such as `X4.exe` and `x4.EXE`. For unbound sets, Game Remote compares game names, ignoring case and spaces at either end. Giving two unbound sets different names makes them separate games. To compare sets with different names, bind both to the same window.

The name of the program is all Game Remote knows of a window. If two different games have a program of the same name, such as `Game.exe` or `javaw.exe`, their sets become variants of one game too, and the phone gets only the active one. The editor says so under the name of the set. Before you play, open the set you need in the editor and press **Make active**.

A new game gets a name that is not taken yet: “New game 2” after “New game”. Otherwise it would be a variant of the first one and would not reach the phone.

If you delete the active set, the first remaining set in folder name order becomes active. The same rule applies on upgrade if you already have several sets for one game.

If the folder still exists but Game Remote cannot read `panel.json`, controls for that game pause. Restoring the file brings the selected set back automatically. You can also choose another set with **“Make active”**.

On your phone, tap the title to switch to another game. If you switch manually, restoring the file leaves your choice in place.

When another tab changes a set, the editor updates even the field with the cursor if you have not started editing it. If the set changes while the delete confirmation is open, deletion is cancelled. Check the new version before trying again.

When saving conflicting changes, you can keep a draft in this tab, reload from disk or confirm an overwrite. If the last edit does not reach the PC when you close the tab, the editor offers to recover the draft the next time you open the same address in the same browser. This requires site storage. If the file has changed in the meantime, overwriting it requires separate confirmation.

Switching to another set and back cancels pending touches and voice commands. Releasing an old button does not interrupt a new press.

After updating Game Remote, reload any open editor and remote pages. Older remotes reconnect and release their keys whenever the game list changes.

When replacing a set, check the folder name in the import dialog. If the set changes, disappears or is switched in another tab, Game Remote cancels the replacement. Start the import again and check the selected set.

### Translations in a set

A set can carry its labels in several languages. An import takes the language chosen in the editor; when that is "Auto" or the set does not have it, the languages of your browser in their order; then English; when there is no English either, the language the set is written in. The language is chosen once: after the import the set is a plain game, and its labels do not change with the language of the interface.

A translation is added to the zip by hand. Unpack the set: `panel.json` names the language it is written in, for example `"language": "en"`. Put a file with the code of the language in its name next to it, for example `panel.ru.json`, and pack everything again:

```json
{
  "name": "Star Citizen",
  "screens": ["Взлёт/Посадка", "Полёт", "Эмоции"],
  "labels": {
    "landing-gear": "Шасси",
    "headlights": "Фары"
  }
}
```

| Field | What it means |
| --- | --- |
| `name` | The name of the game. Optional |
| `about` | The description of the set in this language. Optional: without it the description of `panel.json` stays. A set with this field has to be of format 8 |
| `screens` | The names of all screens, in the same order as in `panel.json`. Optional |
| `labels` | The labels of the buttons by their `id`. A button that is not here keeps its label of `panel.json` |
| `voice`, `voice_on`, `voice_off`, `reply`, `reply_off` | The voice commands and the answers of the buttons in this language, by their `id`: `"voice": { "landing-gear": "шасси" }`. `voice_on` and `voice_off` are the one-way commands of a toggle: to turn it on, and off. A command and an answer are said in their own language, so they are not taken from `panel.json`: a button that is not here is pressed by its label in this language, and answers with it. Only a toggle has `voice_on`, `voice_off` and `reply_off`. A set with these fields has to be of format 5, and one with `voice_on` or `voice_off` of format 6 |

A translation does not name keys or pictures: they are the same for all languages.

### The catalogue of sets

The ready-made sets of the community are installed right from the editor. Press "Catalogue of sets" under the list of games: the program asks GitHub for the list and shows the sets, each with its cover, name, description, languages, number of buttons and size. "Install" downloads a set and makes a game of it, with the same questions as an import of a file. When a set has macros, the list says how many they are and in which window they press keys. A set that needs a newer version of Game Remote names it in place of the button.

For the catalogue the program goes to GitHub only on these two presses: when you open the window and when you press "Install". By itself, without a press, it asks GitHub only for the number of the latest version. The requests say nothing about you or your PC but the network address that any site sees. A downloaded set is taken only when it is, byte for byte, the one the list names, and it passes the same check as a file chosen by hand. When GitHub does not answer, the window says so. "The catalogue is being updated right now" means that the list and the files of the sets are just being changed: open the window again in a minute.

The same sets are there as files on the page [Sets / Наборы](https://github.com/godsfear/game-remote/releases/tag/panel-sets): a zip can be downloaded and imported by hand. The sets themselves are collected in the folder [`sets`](../sets/README.md) of the repository; it also says how to send your own set and which pictures may go into it. Every set of the catalogue is checked automatically: the program must import it in each of its languages.

## How access works

The QR code holds a link with a one-time code. The first device that opens it gets a key of its own, and the code stops working: a photo of the screen or a forwarded link lets nobody else in. A code that was not used lives for five minutes, then the page on the PC draws a new one. The device keeps the key in the browser and connects by itself from then on, without the QR code. Without a key the remote accepts no command.

The key belongs to the address the remote was opened at: a browser keeps it separately for every address. When the router gives the PC another IP address, the old link and the shortcut on the home screen stop opening, and at the new address the phone asks to scan the QR code again. The old entry stays in the list of devices; the cross removes it. To avoid this, give the PC a fixed address in the settings of the router, or choose the name of the computer (`pc-name.local`) in the list "Address" before you scan: it does not change with the IP. Not every phone and router opens a link by name, so check it once.

All paired devices are on the PC page in the list "Phones and tablets": who is connected now and when each was seen last. A click on a name renames the device, the cross disconnects it: the key stops working at once, the keys that are down are released, and the device asks to scan the QR code again. To connect one more, press "Show the QR code". When you closed the remote on a phone that is paired already, there is no need to pair it again: open the same page from the browser history or from its icon on the home screen, or scan this very code. The pairing stays, and the device does not have to be removed from the list. When the camera does not read the code, the button under it copies the link, which can be sent to the phone; it works once too.

The list is kept in `%LOCALAPPDATA%\GameRemote\game-remote.sqlite3`. The keys themselves are not there, only their hashes.

A phone that was connected to an earlier build with a shared key must be paired again: scan the QR code once more.

## Games with anti-cheat

Games that are protected against software input do not see the presses. Undecember behaves so: the game does not react to the buttons of the remote, also when Game Remote runs as administrator. The remote may say "Windows refused the key press" then, or it may show the press as sent: such protection is built in different ways. The program will not work around such protection.

## What to check and tell

- How the antivirus and SmartScreen react to the exe.
- Connect a second device, rename it and disconnect it. After the program is restarted, the phone must connect by itself, without the QR code. After the router is restarted too, when the address of the PC stayed the same.
- Tie a panel to the window of a game: outside the game the phone must say "The game window is not active", in the game the buttons must work. Is the game in the list of windows, and is there too much else in it?
- Switch to the window of a bound game on the PC: the phone must open its panel by itself and give three short pulses. Is the pause after that in the way (a fraction of a second when touches are not taken)? Does a game chosen on the phone by hand stay on the screen until you leave the window of the game and come back to it?
- Build a macro of two or three steps for your game: do all the steps work, are the pauses between them long enough, does a second touch stop it? Does the macro stop when you switch to another window in the middle of it?
- Does the remote open from the QR code at the first try? When the list of addresses on the PC page has the name of the computer (`pc-name.local`), does the remote open by it?
- Is it convenient to build a panel in the editor and to record shortcuts?
- An evening of play with a real panel: is a delay noticeable, are there missed presses or stuck keys?
- Does the screen of the phone go dark while the remote is open? The page plays an invisible video to keep the screen on; whether that works on your phone is not known in advance.
- The settings of the remote (the "⋮" button): which delay to the PC and back the remote shows on your home Wi-Fi, whether full screen works, whether the vibration is felt, how the shortcut on the home screen looks.
- Lock the phone for a minute and unlock it: the remote must be connected again within a couple of seconds.
- Are the size and the layout of the buttons convenient in portrait and in landscape?
- The icons on the phone: do they show, are they in the colour of the game, does the tile lie under the buttons whole? An old phone and an iPhone are worth a special look: an icon is drawn with a mask, and browsers differ in how they support it.
- What happens when the Wi-Fi of the phone is turned off with a button held: the key must be released within 3 seconds.
- Open "Catalogue of sets" and install a set: does the list come with its covers and descriptions, does the game appear? What does the window say when it is opened without the internet?

The logs are in `%LOCALAPPDATA%\GameRemote\logs`.
