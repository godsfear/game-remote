// Checks the phone panel and the PC page in a real browser with touch emulation.
//
//   npm install --no-save playwright && npx playwright install chromium
//   node tests/browser/check.js [folder for screenshots]
//
// It starts its own Game Remote with fake input, a temporary data folder and
// free ports. PYTHON chooses the interpreter (default: python).

const { chromium } = require('playwright');
const { execFileSync, spawn } = require('child_process');
const fs = require('fs');
const net = require('net');
const os = require('os');
const path = require('path');
const zlib = require('zlib');

const shots = process.argv[2];
const python = process.env.PYTHON || 'python';
const dataDir = fs.mkdtempSync(path.join(os.tmpdir(), 'game-remote-browser-'));
let editor;
let remote;
let server = null;
let failed = 0;

function ok(name, condition, extra = '') {
  if (!condition) failed += 1;
  console.log(`${condition ? 'ok  ' : 'FAIL'} ${name}${extra ? ` (${extra})` : ''}`);
}

const sleep = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

async function until(check, ms = 6000) {
  const end = Date.now() + ms;
  while (Date.now() < end) {
    try {
      if (await check()) return true;
    } catch { /* not ready yet */ }
    await sleep(50);
  }
  return false;
}

function freePort() {
  return new Promise((resolve) => {
    const probe = net.createServer();
    probe.listen(0, '127.0.0.1', () => {
      const { port } = probe.address();
      probe.close(() => resolve(port));
    });
  });
}

async function startServer(ports, folder = dataDir) {
  const env = {
    ...process.env,
    LANG: 'ru_RU.UTF-8',
    LC_ALL: '',
    GAME_REMOTE_DATA_DIR: folder,
    GAME_REMOTE_EDITOR_PORT: String(ports.editor),
    GAME_REMOTE_REMOTE_PORT: String(ports.remote),
  };
  const args = ['-m', 'game_remote', '--no-browser', '--no-tray', '--fake-input'];
  server = spawn(python, args, { env, stdio: 'ignore' });
  const started = await until(async () => (await fetch(`${remote}/api/health`)).ok, 20000);
  if (!started) throw new Error('Game Remote did not start');
}

function killServer() {
  if (server) server.kill('SIGKILL');
  server = null;
}

// What a button and its sign look like while a finger is on the button: the
// filters the page gives to the two. The class is what a touch gives; the look
// changes smoothly, so it is read when the change is over, and the button is
// let go and comes to rest before anything else looks at it.
async function pressedLook(button) {
  await button.evaluate((node) => node.classList.add('down'));
  await sleep(200);
  const look = await button.evaluate((node) => ({
    button: getComputedStyle(node).filter,
    sign: node.querySelector('.sign') ? getComputedStyle(node.querySelector('.sign')).filter : '',
  }));
  await button.evaluate((node) => node.classList.remove('down'));
  await sleep(200);
  return look;
}

// Takes a temporary folder away. The program was stopped a moment ago and
// holds its files for a second yet: Windows refuses then, so the removal is
// tried again after a pause. (The retries of fs.rmSync itself did not help:
// in Node 24 they were over before the files were let go.) A folder that
// stays is left in the temporary folder of the system and is no failure.
async function removeFolder(folder) {
  for (let attempt = 0; attempt < 20; attempt += 1) {
    try {
      fs.rmSync(folder, { recursive: true, force: true });
      return;
    } catch {
      await sleep(250);
    }
  }
  console.warn(`could not remove ${folder}`);
}

const status = async () => (await fetch(`${editor}/api/status`)).json();
// The link inside the QR code, pointed at this machine. Its code works once.
const pairLink = async () => {
  const { links } = await (await fetch(`${editor}/api/links`)).json();
  return `${remote}/#pair=${links[0].url.split('#pair=')[1]}`;
};
const held = async () => JSON.stringify((await status()).held_keys);
const shot = (page, name, options = {}) => (
  shots ? page.screenshot({ path: path.join(shots, `${name}.png`), ...options }) : null
);

function writePanel(id, panel) {
  const folder = path.join(dataDir, 'panels', id);
  fs.mkdirSync(folder, { recursive: true });
  const text = typeof panel === 'string' ? panel : JSON.stringify(panel, null, 2);
  fs.writeFileSync(path.join(folder, 'panel.json'), text);
}

// A plain PNG of the given size, to upload as a button picture. With `alpha`
// it is as clear as that all over: 0 is not there at all, 255 is solid. With
// `solid` = [left, top, right, bottom] the pixels of that box are solid.
function png(width, height, [red, green, blue], alpha, solid) {
  const chunk = (type, data) => {
    const body = Buffer.concat([Buffer.from(type), data]);
    const head = Buffer.alloc(4);
    head.writeUInt32BE(data.length);
    const tail = Buffer.alloc(4);
    tail.writeUInt32BE(zlib.crc32(body));
    return Buffer.concat([head, body, tail]);
  };
  const header = Buffer.alloc(13);
  header.writeUInt32BE(width, 0);
  header.writeUInt32BE(height, 4);
  const pixel = alpha === undefined ? [red, green, blue] : [red, green, blue, alpha];
  header.set([8, pixel.length === 4 ? 6 : 2, 0, 0, 0], 8); // 8 bits per channel, RGB or RGBA
  const row = Buffer.concat([Buffer.from([0]), Buffer.alloc(width * pixel.length, Buffer.from(pixel))]);
  const [left, top, right, bottom] = solid || [0, 0, 0, 0];
  const crossed = Buffer.from(row);
  for (let x = left; x < right; x += 1) crossed[1 + x * 4 + 3] = 255;
  const pixels = Buffer.concat(Array.from({ length: height }, (_, y) => (y >= top && y < bottom ? crossed : row)));
  return Buffer.concat([
    Buffer.from([0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a]),
    chunk('IHDR', header),
    chunk('IDAT', zlib.deflateSync(pixels)),
    chunk('IEND', Buffer.alloc(0)),
  ]);
}

// The plain panel the checks below work with, in place of the ready-made one.
function seedDemo() {
  const code = 'import json; from game_remote.panels import demo_panel; '
    + 'print(json.dumps(demo_panel(russian=True).model_dump(exclude_none=True)))';
  writePanel('demo', execFileSync(python, ['-c', code], { encoding: 'utf8' }));
  fs.writeFileSync(path.join(dataDir, 'settings.json'), JSON.stringify({ samples: ['star-citizen'] }));
}

// Where every button of the panel lies, what lies under it and which sign it has.
const tiles = (page, grid) => page.evaluate((selector) => {
  const box = (node) => {
    const { left, top, right, bottom, width, height } = node.getBoundingClientRect();
    return { left, top, right, bottom, width, height };
  };
  const area = document.querySelector(selector);
  const buttons = [...area.querySelectorAll('.btn')];
  return {
    grid: box(area),
    buttons: buttons.map(box),
    under: buttons.map((node) => getComputedStyle(node).backgroundImage),
    signs: buttons.map((node) => (
      (node.querySelector('.sign-shape')?.style.getPropertyValue('--sign') || '').match(/signs\/(.+)\.svg/)?.[1] || ''
    )),
  };
}, grid);

// Square, all of one size, inside the grid, and not on top of each other.
function squaresFit({ grid, buttons }, least) {
  const near = (a, b) => Math.abs(a - b) < 1;
  const apart = (a, b) => a.right <= b.left + 1 || b.right <= a.left + 1
    || a.bottom <= b.top + 1 || b.bottom <= a.top + 1;
  return buttons.every((b) => near(b.width, b.height) && near(b.width, buttons[0].width)
      && b.width >= least
      && b.left >= grid.left - 1 && b.right <= grid.right + 1
      && b.top >= grid.top - 1 && b.bottom <= grid.bottom + 1)
    && buttons.every((a, i) => buttons.every((b, j) => i === j || apart(a, b)));
}

// A new user's first start: the ready-made Star Citizen panel, its buttons put
// together of one tile and the signs of the program.
async function firstRun(browser, ports, phoneOptions, watch) {
  const folder = fs.mkdtempSync(path.join(os.tmpdir(), 'game-remote-first-'));
  await startServer(ports, folder);
  try {
    const phone = await browser.newContext({ ...phoneOptions, locale: 'ru-RU' });
    const page = await phone.newPage();
    watch(page, 'first phone');
    await page.goto(await pairLink());
    await page.waitForSelector('#status.online');
    ok('first start shows the Star Citizen panel', (await page.locator('#panel-name').textContent()) === 'Star Citizen');
    ok(
      'it has the six buttons in the system language',
      (await page.locator('.btn .label').allTextContents()).join() === 'Flight Ready,ATC,Шасси,Фары,VTOL,Карта'
    );
    ok('every button lies on the tile of the game and has its sign', await until(async () => {
      const { under, signs } = await tiles(page, '#grid');
      return under.every((picture) => picture.includes('/panel-files/star-citizen/tile.jpg'))
        && signs.join() === 'sc-flight-ready,sc-atc,sc-landing-gear,sc-headlights,sc-vtol,sc-starmap';
    }));
    ok('and no picture of its own', (await page.locator('#grid .btn img').count()) === 0);
    // A sign glows while its button does something, and only then.
    const glow = (view, grid, id) => view.locator(`${grid} .btn[data-button="${id}"] .sign`).evaluate(
      (sign) => [getComputedStyle(sign).filter, getComputedStyle(sign.parentElement).filter],
    );
    ok('a sign at rest does not glow', (await glow(page, '#grid', 'flight-ready'))[0] === 'none');
    ok('the sign of a toggle that is on glows', (await glow(page, '#grid', 'landing-gear'))[0].includes('drop-shadow'));
    ok('and of one that is off does not', (await glow(page, '#grid', 'headlights'))[0] === 'none');
    const pressed = await pressedLook(page.locator('.btn[data-button="flight-ready"]'));
    ok('a sign glows in the colour of the game while a finger is on its button, and the button is not bleached for it',
      pressed.sign.includes('drop-shadow(rgb(70, 215, 255)') && pressed.button === 'none', JSON.stringify(pressed));
    const background = () => page.evaluate(async () => {
      const url = getComputedStyle(document.body).backgroundImage.slice(5, -2);
      const picture = new Image();
      picture.src = url;
      await picture.decode();
      return `${new URL(url).pathname} ${picture.naturalWidth}`;
    });
    ok('the background picture is behind the panel', (await background()) === '/panel-files/star-citizen/background.jpg 941');
    let layout = await tiles(page, '#grid');
    ok('upright: square buttons in two columns fill the width', squaresFit(layout, 180)
      && new Set(layout.buttons.map((b) => Math.round(b.left))).size === 2, JSON.stringify(layout.buttons[0]));
    ok('the buttons stand in the middle of the screen', Math.abs(
      (layout.buttons[0].top - layout.grid.top) - (layout.grid.bottom - layout.buttons[5].bottom)
    ) < 4);
    await shot(page, 'phone-star-citizen');

    await page.locator('.btn[data-button="flight-ready"]').tap();
    ok('Flight Ready presses right Alt + R', await until(async () => (await status()).recent[0]?.keys === 'Right Alt+R'), JSON.stringify((await status()).recent[0]));
    await page.locator('.btn[data-button="atc"]').tap();
    ok('ATC presses left Alt + N', await until(async () => (await status()).recent[0]?.keys === 'Alt+N'), JSON.stringify((await status()).recent[0]));
    ok('no key stays down after the taps', await until(async () => (await held()) === '[]'));

    // The marks of a button lie above its tile. A strip of its left edge and
    // its top right corner, as pictures: they change when the mark does.
    const strips = async (view, node) => {
      // The tile is there before the pictures are taken: it would change them too.
      await view.evaluate(async () => {
        const picture = new Image();
        picture.src = getComputedStyle(document.querySelector('.btn')).backgroundImage.slice(5, -2);
        await picture.decode();
      });
      const box = await node.boundingBox();
      const edge = { x: box.x, y: box.y + box.height / 2 - 10, width: 8, height: 20 };
      const corner = { x: box.x + box.width - 60, y: box.y, width: 60, height: 40 };
      return [await view.screenshot({ clip: edge }), await view.screenshot({ clip: corner })];
    };
    const gear = page.locator('.btn[data-button="landing-gear"]');
    ok('a ship starts with its gear down: the toggle is lit', (await gear.getAttribute('aria-pressed')) === 'true');
    const lit = await strips(page, gear);
    await gear.tap();
    await page.waitForSelector('.btn[data-button="landing-gear"][aria-pressed="false"]');
    await sleep(300); // the look of a pressed button fades
    const dark = await strips(page, gear);
    ok('the frame of a lit toggle shows on the tile', !lit[0].equals(dark[0]));
    ok('and so does its lamp', !lit[1].equals(dark[1]));
    await gear.tap();
    await page.waitForSelector('.btn[data-button="landing-gear"][aria-pressed="true"]');

    await page.setViewportSize({ width: 915, height: 412 });
    await page.waitForSelector('#grid.wide');
    layout = await tiles(page, '#grid');
    ok('on its side: two even rows of three', squaresFit(layout, 120)
      && new Set(layout.buttons.map((b) => Math.round(b.top))).size === 2
      && new Set(layout.buttons.map((b) => Math.round(b.left))).size === 3, JSON.stringify(layout.buttons[0]));
    await shot(page, 'phone-star-citizen-wide');
    await page.setViewportSize({ width: 412, height: 915 });

    const pc = await browser.newContext({ viewport: { width: 1280, height: 900 }, locale: 'ru-RU' });
    const desk = await pc.newPage();
    watch(desk, 'first editor');
    await desk.goto(editor);
    await desk.waitForSelector('#preview .btn');
    ok('the editor opens the ready-made panel', (await desk.locator('#game-name').inputValue()) === 'Star Citizen');
    layout = await tiles(desk, '#preview');
    ok('the preview shows the same square buttons', squaresFit(layout, 60)
      && layout.under.every((picture) => picture.includes('/panel-files/star-citizen/tile.jpg'))
      && layout.signs.join() === 'sc-flight-ready,sc-atc,sc-landing-gear,sc-headlights,sc-vtol,sc-starmap',
    JSON.stringify([layout.buttons[0], layout.signs]));
    ok('the preview lights the sign of the toggle that is on, and no other',
      (await glow(desk, '#preview', 'landing-gear'))[0].includes('drop-shadow')
      && (await glow(desk, '#preview', 'flight-ready'))[0] === 'none');
    ok('the editor shows the tile and the colours of the signs of the game',
      (await desk.locator('#tile-thumb.set').count()) === 1
      && (await desk.locator('#sign-color').inputValue()) === '#e2fdfe'
      && (await desk.locator('#sign-glow').inputValue()) === '#46d7ff' && await desk.locator('#sign-glow-on').isChecked());
    ok('the preview shows the background', await desk.evaluate(() => getComputedStyle(document.getElementById('phone')).backgroundImage.includes('background.jpg')));
    ok('the editor shows the background and the shape', (await desk.locator('#background-thumb.set').count()) === 1
      && (await desk.locator('#shape [data-shape="square"]').getAttribute('aria-pressed')) === 'true');
    await shot(desk, 'editor-star-citizen');
    const atc = desk.locator('#preview .btn[data-button="atc"]');
    const unselected = await strips(desk, atc);
    await atc.click();
    await desk.waitForSelector('#preview .btn.selected[data-button="atc"]');
    ok('the frame of the selected button shows on the tile', !unselected[0].equals((await strips(desk, atc))[0]));
    ok('the sign of the chosen button stands in its row',
      (await desk.locator('#sign-thumb .sign-shape').evaluate((shape) => shape.style.getPropertyValue('--sign'))).includes('sc-atc.svg'));

    const saved = () => desk.waitForFunction(() => document.getElementById('save-state').textContent === 'Сохранено');
    await desk.locator('#shape [data-shape="fill"]').click();
    await saved();
    ok('"fill the screen" reaches the phone', await until(() => page.locator('#grid:not(.square)').count()));
    layout = await tiles(page, '#grid');
    ok('then the buttons take the whole grid', layout.buttons[5].bottom > layout.grid.bottom - 20
      && layout.buttons[0].top < layout.grid.top + 20);
    await desk.locator('#background-remove').click();
    await saved();
    ok('a removed background leaves the phone', await until(() => page.evaluate(() => getComputedStyle(document.body).backgroundImage === 'none')));
    ok('and the preview', await desk.evaluate(() => getComputedStyle(document.getElementById('phone')).backgroundImage === 'none'));

    const [chooser] = await Promise.all([
      desk.waitForEvent('filechooser'),
      desk.locator('#background-choose').click(),
    ]);
    await chooser.setFiles({ name: 'cockpit.png', mimeType: 'image/png', buffer: png(1200, 2400, [20, 40, 60]) });
    await saved();
    await desk.locator('#shape [data-shape="square"]').click();
    await saved();
    ok('an own background is kept large enough for a phone screen', await until(async () => (
      (await background()).endsWith(' 960')
    )), await background());
    ok('square buttons are back', squaresFit(await tiles(page, '#grid'), 180));

    // A phone can stretch the buttons over its own screen, whatever the game says.
    const stretched = async () => {
      const now = await tiles(page, '#grid');
      return (await page.locator('#grid:not(.square)').count()) === 1
        && now.buttons[5].bottom > now.grid.bottom - 20 && now.buttons[0].top < now.grid.top + 20;
    };
    await page.locator('#menu-open').tap();
    ok('a phone shows a game the way it was made at first',
      (await page.locator('#menu-stretch').getAttribute('aria-pressed')) === 'false');
    await page.locator('#menu-stretch').tap();
    ok('the switch of the phone shows that it is on',
      (await page.locator('#menu-stretch').getAttribute('aria-pressed')) === 'true');
    await page.locator('#menu-close').tap();
    ok('the phone stretches square buttons over its screen', await stretched());
    await shot(page, 'phone-stretched');
    ok('the game itself stays square: the editor and other phones show it so',
      (await desk.locator('#shape [data-shape="square"]').getAttribute('aria-pressed')) === 'true');
    await page.reload();
    await page.waitForSelector('#status.online');
    ok('the phone remembers that it stretches the buttons', await until(stretched));
    await page.locator('#menu-open').tap();
    await page.locator('#menu-stretch').tap();
    await page.locator('#menu-close').tap();
    ok('switched off, the buttons are square again', squaresFit(await tiles(page, '#grid'), 180));

    // A phone can write onto every button the keys it presses: a cheat sheet.
    const keys = () => page.locator('#grid .btn').evaluateAll((buttons) => buttons.map((button) => {
      const node = button.querySelector('.keys');
      const [inner, outer] = [node.getBoundingClientRect(), button.getBoundingClientRect()];
      // What the mark of the button takes of its other corner.
      const mark = { hold: 21, toggle: 28, macro: 18 }[button.className.split(' ')[1]] || 5;
      return {
        text: node.textContent,
        shown: getComputedStyle(node).display !== 'none',
        // Inside the button, and clear of the mark in its other corner.
        fits: inner.left >= outer.left && inner.top >= outer.top && inner.right <= outer.right - mark,
        whole: node.scrollWidth <= node.clientWidth,
      };
    }));
    ok('the phone is told the keys of the buttons, as a person reads them',
      (await keys()).slice(0, 3).map((button) => button.text).join('|') === 'Right Alt+R|Alt+N|N', JSON.stringify(await keys()));
    ok('and does not show them until it is asked to', (await keys()).every((button) => !button.shown));
    await page.locator('#menu-open').tap();
    ok('the switch of the keys is off at first', (await page.locator('#menu-keys').getAttribute('aria-pressed')) === 'false');
    await page.locator('#menu-keys').tap();
    ok('and shows that it is on', (await page.locator('#menu-keys').getAttribute('aria-pressed')) === 'true');
    await page.locator('#menu-close').tap();
    ok('the phone writes the keys into the corner of every button, whole',
      (await keys()).every((button) => button.shown && button.fits && button.whole), JSON.stringify(await keys()));
    await shot(page, 'phone-keys');
    // Keys that are longer than their room lose their beginning: the last key says most.
    const cut = await page.locator('#grid .btn .keys').first().evaluate((node) => {
      node.style.maxWidth = '34px';
      const [frame, text] = [node.getBoundingClientRect(), node.firstElementChild.getBoundingClientRect()];
      node.style.maxWidth = '';
      return { start: text.left < frame.left - 1, end: text.right <= frame.right + 1, width: frame.width };
    });
    ok('keys too long for their room are cut at the beginning, not at the end',
      cut.start && cut.end && cut.width <= 34, JSON.stringify(cut));
    ok('the preview of the editor stays without them', (await desk.locator('#preview .keys').count()) === 0);
    await page.reload();
    await page.waitForSelector('#status.online');
    ok('the phone remembers that it shows the keys', await until(async () => (
      (await page.locator('#grid .btn').count()) > 0 && (await keys()).every((button) => button.shown)
    )));
    await page.locator('#menu-open').tap();
    await page.locator('#menu-keys').tap();
    await page.locator('#menu-close').tap();
    ok('switched off, the keys are gone again', (await keys()).every((button) => !button.shown));
    await phone.close();
    await pc.close();
  } finally {
    killServer();
    await removeFolder(folder);
  }
}

const X4 = {
  name: 'X4: Foundations',
  columns: 2,
  buttons: [
    { id: 'map', label: 'Карта', keys: 'KeyM' },
    { id: 'stop', label: 'Стоп', keys: 'Backspace', color: '#c44f6a' },
    { id: 'boost', label: 'Ускорение', keys: 'Tab', type: 'hold', color: '#2f9e62' },
    { id: 'radio', label: 'Связь', keys: 'ControlLeft+KeyR' },
    { id: 'long', label: 'Очень длинная подпись кнопки, проверка', keys: 'ShiftLeft+KeyD' },
  ],
};

// Isolate delayed input, recovery and competing writes from the walkthrough.
async function checkSetChanges(browser, ports, phoneOptions) {
  const folder = fs.mkdtempSync(path.join(os.tmpdir(), 'game-remote-changes-'));
  const file = (id) => path.join(folder, 'panels', id, 'panel.json');
  const write = (id, data) => {
    fs.mkdirSync(path.dirname(file(id)), { recursive: true });
    fs.writeFileSync(file(id), JSON.stringify(data));
  };
  const game = { name: 'Smoke', columns: 2, buttons: [{ id: 'run', label: 'Run', type: 'hold', keys: 'KeyP' }] };
  const changed = { ...game, columns: 5, buttons: [{ ...game.buttons[0], keys: 'KeyM' }] };
  fs.writeFileSync(path.join(folder, 'settings.json'), JSON.stringify({ samples: ['star-citizen'] }));
  write('a', game);
  write('b', game);
  write('z', { name: 'Other', buttons: [] });
  await startServer(ports, folder);
  const phone = await browser.newContext(phoneOptions);
  const pc = await browser.newContext();
  const desk = await pc.newPage();
  try {
    const page = await phone.newPage();
    const snapshot = async () => (await fetch(`${editor}/api/panels`)).json();
    const save = async (id, panel) => {
      const version = (await snapshot()).panel_versions[id];
      const response = await fetch(`${editor}/api/panels/${id}`, {
        method: 'PUT', headers: { Origin: editor, 'Content-Type': 'application/json', 'If-Match': `"${version}"` },
        body: JSON.stringify(panel),
      });
      if (!response.ok) throw new Error(`save ${id} failed (${response.status})`);
    };
    let resume;
    const delay = new Promise((resolve) => { resume = resolve; });
    let queued = false;
    await page.routeWebSocket('**/ws', (ws) => {
      const pc = ws.connectToServer();
      let chain = Promise.resolve();
      ws.onMessage((data) => {
        chain = chain.then(async () => {
          if (JSON.parse(data).type === 'down') { queued = true; await delay; }
          pc.send(data);
        });
      });
    });
    await page.goto(await pairLink());
    const run = page.locator('.btn[data-button="run"]');
    await run.waitFor();
    const touch = await phone.newCDPSession(page);
    const box = await run.boundingBox();
    await touch.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [{ x: box.x + 10, y: box.y + 10, id: 1 }] });
    ok('the old touch was sent before the edit', await until(() => queued));
    await save('a', { ...changed, buttons: [{ ...changed.buttons[0], label: 'New' }] });
    await run.getByText('New', { exact: true }).waitFor();
    resume();
    await touch.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
    await sleep(300);
    ok('a delayed touch never reaches the replacement binding', !(await status()).recent.length && await held() === '[]');
    await save('a', game);
    const selected = () => page.evaluate(() => localStorage.getItem('gameRemote.panel'));
    const pause = async () => {
      fs.writeFileSync(file('a'), '{');
      await page.waitForSelector('#message:not([hidden])');
      ok('a broken file pauses the phone without changing selection', await selected() === 'a' && await page.locator('.btn').count() === 0);
    };
    await pause();
    write('a', game);
    await run.waitFor();
    ok('repair restores the selected game', await selected() === 'a');
    await pause();
    await page.click('#panel-name');
    await page.getByText('Other', { exact: true }).click();
    write('a', game);
    await page.waitForSelector('#panel-name.many');
    ok('repair respects a manual choice during the outage', await selected() === 'z');

    // Hold the editor poll to deterministically edit between a read and a write.
    const initial = await status();
    await desk.route('**/api/status', (route) => route.fulfill({ json: initial }));
    await desk.goto(editor);
    await desk.click('[data-panel="b"]');
    await save('b', changed);
    await desk.click('#activate-set');
    ok('stale activation reloads the edited set without activating it', await until(async () => (
      await desk.locator('#columns').textContent() === '5' && (await snapshot()).alternatives.b === 'a'
    )));
    await save('b', game);
    await desk.click('#columns-less');
    await desk.waitForSelector('#conflict-dialog[open]');
    await desk.click('#conflict-dialog [value="keep"]');
    ok('a conflicting draft stays local', await desk.locator('#columns').textContent() === '4'
      && (await snapshot()).panels.find((p) => p.id === 'b').buttons[0].keys === 'KeyP');
    await desk.click('#columns-less');
    await desk.click('#conflict-dialog [value="reload"]');
    ok('discarding a draft loads the current version', await until(async () => await desk.locator('#columns').textContent() === '2'));
    await desk.click('#activate-set');
    ok('the reviewed version can be activated', await until(async () => (await snapshot()).alternatives.b === 'b'));

    // Two real tabs. The focused field must not keep old text with a new version.
    const first = await desk.context().newPage();
    const second = await desk.context().newPage();
    for (const tab of [first, second]) {
      await tab.goto(editor);
      await tab.click('[data-panel="z"]');
    }
    const url = `${editor}/api/panels/z`;
    const storedName = async () => (await snapshot()).panels.find((p) => p.id === 'z')?.name;
    await first.bringToFront();
    await first.focus('#game-name');
    await second.fill('#game-name', 'Flight');
    ok('the focused name follows an edit in another tab', await until(async () => (
      await first.inputValue('#game-name') === 'Flight' && await first.evaluate(() => document.activeElement.id === 'game-name')
    )));
    await first.press('#game-name', 'End');
    await first.keyboard.type('X');
    ok('typing continues from the version actually displayed', await until(async () => await storedName() === 'FlightX'));
    await second.close();

    const question = first.waitForEvent('dialog');
    const deletion = first.click('#delete-game');
    const prompt = await question;
    await save('z', { name: 'Changed', buttons: [] });
    const refused = first.waitForResponse((r) => r.url() === url && r.request().method() === 'DELETE');
    await prompt.accept();
    await deletion;
    ok('an edit during the confirmation prevents deletion and refreshes the tab',
      (await refused).status() === 412 && await until(async () => await first.inputValue('#game-name') === 'Changed')
      && await storedName() === 'Changed');

    // Delay only the response. The previous write is already on disk.
    let committed;
    const stored = new Promise((resolve) => { committed = resolve; });
    let deliver;
    const delivery = new Promise((resolve) => { deliver = resolve; });
    await first.route(url, async (route) => {
      const response = await route.fetch();
      committed(response.status());
      await delivery;
      await route.fulfill({ response }).catch(() => {});
    }, { times: 1 });
    await first.fill('#game-name', 'First');
    ok('the previous save is committed', await Promise.race([stored, sleep(6000)]) === 200);
    await first.fill('#game-name', 'Latest');
    await first.goto('about:blank');
    ok('leaving before the first response still saves the last edit',
      await until(async () => await storedName() === 'Latest'));
    deliver();
    await first.goto(editor);
    await first.waitForSelector('[data-panel="z"]');
    await first.click('[data-panel="z"]');
    ok('a successful keepalive leaves no recovery prompt', !await first.isVisible('#recover-dialog'));

    // Lost keepalive: reopen in the same browser and recover explicitly.
    // Chromium can deliver a keepalive to localhost even under CDP's offline
    // emulation. Fail the request explicitly before it leaves this page.
    await first.evaluate(() => {
      const send = window.fetch;
      window.fetch = (url, init) => (init?.keepalive
        ? Promise.reject(new TypeError('Failed to fetch')) : send(url, init));
    });
    await first.fill('#game-name', 'Recovered');
    await first.goto('about:blank');
    await sleep(200);
    ok('the offline edit has not reached the PC', await storedName() === 'Latest');
    await save('z', { name: 'Intervening edit', buttons: [] });
    await first.goto(editor);
    await first.click('#recover-dialog [value="restore"]', { timeout: 6000 });
    await first.waitForSelector('#conflict-dialog[open]', { timeout: 6000 });
    ok('recovery respects an intervening edit', await storedName() === 'Intervening edit');
    await first.click('#conflict-replace');
    ok('the browser offers and restores the unsent edit', await until(async () => await storedName() === 'Recovered'));

    // Every start of the program gives every set a new version. A draft whose
    // file is still what the draft began from is saved without the question
    // of a conflict: nobody else changed anything.
    await first.evaluate(() => {
      const send = window.fetch;
      window.fetch = (url, init) => (init?.keepalive
        ? Promise.reject(new TypeError('Failed to fetch')) : send(url, init));
    });
    await first.fill('#game-name', 'After restart');
    await first.goto('about:blank');
    await sleep(200);
    ok('the edit before the restart has not reached the PC', await storedName() === 'Recovered');
    const versionBefore = (await snapshot()).panel_versions.z;
    const later = new Date(Date.now() + 5000);
    fs.utimesSync(file('z'), later, later); // the same text, read anew: a new version
    ok('the file was read anew', await until(async () => (await snapshot()).panel_versions.z !== versionBefore));
    await first.goto(editor);
    await first.click('#recover-dialog [value="restore"]', { timeout: 6000 });
    ok('a draft outlives a restart without a false conflict',
      await until(async () => await storedName() === 'After restart')
      && !await first.isVisible('#conflict-dialog'));
    await first.close();
  } finally {
    await pc.close();
    await phone.close();
    killServer();
    await removeFolder(folder);
  }
}

async function main() {
  const ports = { editor: await freePort(), remote: await freePort() };
  editor = `http://127.0.0.1:${ports.editor}`;
  remote = `http://127.0.0.1:${ports.remote}`;
  if (shots) fs.mkdirSync(shots, { recursive: true });

  const browser = await chromium.launch();
  const errors = [];
  const watch = (page, name) => {
    page.on('console', (m) => { if (m.type() === 'error') errors.push(`${name}: ${m.text()}`); });
    page.on('pageerror', (e) => errors.push(`${name}: ${e}`));
  };
  const phoneOptions = {
    viewport: { width: 412, height: 915 },
    hasTouch: true,
    isMobile: true,
    deviceScaleFactor: 2,
    userAgent: 'Mozilla/5.0 (Linux; Android 13; Pixel 7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/120.0.0.0 Mobile Safari/537.36',
  };

  await firstRun(browser, ports, phoneOptions, watch);
  await checkSetChanges(browser, ports, phoneOptions);
  seedDemo();
  await startServer(ports);

  // ---- phone: connect -------------------------------------------------------
  const phone = await browser.newContext({ ...phoneOptions, locale: 'ru-RU' });
  const page = await phone.newPage();
  watch(page, 'phone');
  const firstLink = await pairLink();
  await page.goto(firstLink);
  await page.waitForSelector('#status.online');
  ok('the code is taken out of the address bar', !page.url().includes('pair'));
  ok('the phone is in the list under its model name', (await status()).devices.map((d) => d.name).join() === 'Pixel 7');
  ok('six demo buttons are drawn', (await page.locator('.btn').count()) === 6);
  ok('interface follows the browser language', (await page.locator('#status-text').textContent()) === 'На связи');
  ok('demo panel follows the system language', (await page.locator('#panel-name').textContent()) === 'Демо');
  ok('PC counts the phone', (await status()).phones === 1);
  const plainLook = await pressedLook(page.locator('#grid .btn').first());
  ok('a plain button grows brighter under a finger', plainLook.button === 'brightness(1.35)', JSON.stringify(plainLook));
  await shot(page, 'phone-portrait');

  // Real multi-touch through the DevTools protocol. touchStart adds fingers,
  // touchEnd lifts the listed ones.
  const cdp = await phone.newCDPSession(page);
  const touch = (type, touchPoints) => cdp.send('Input.dispatchTouchEvent', { type, touchPoints });
  const center = async (id) => {
    const box = await page.locator(`.btn[data-button="${id}"]`).boundingBox();
    return { x: Math.round(box.x + box.width / 2), y: Math.round(box.y + box.height / 2) };
  };
  const [map, fwd, run, jump] = [
    await center('map'), await center('forward'), await center('run'), await center('jump'),
  ];

  // ---- phone: tap, hold, several fingers ------------------------------------
  await touch('touchStart', [{ ...map, id: 1 }]);
  ok('a tap acts on touch, before the finger lifts', await until(async () => (await status()).recent[0]?.keys === 'M'));
  await touch('touchEnd', [{ ...map, id: 1 }]);
  ok('a tap releases the key by itself', await until(async () => (await held()) === '[]'));

  await touch('touchStart', [{ ...fwd, id: 1 }]);
  ok('hold keeps the key down', await until(async () => (await held()) === '["KeyW"]'));
  ok('held button looks pressed', (await page.locator('.btn[data-button="forward"].down').count()) === 1);
  await touch('touchStart', [{ ...fwd, id: 1 }, { ...run, id: 2 }]);
  ok('a second finger holds a second key', await until(async () => (await held()) === '["KeyW","ShiftLeft"]'));
  await shot(page, 'phone-two-fingers');
  await touch('touchStart', [{ ...fwd, id: 1 }, { ...run, id: 2 }, { ...jump, id: 3 }]);
  await touch('touchEnd', [{ ...jump, id: 3 }]);
  ok('a third finger taps while two hold', await until(async () => {
    const now = await status();
    return now.recent[0].keys === 'Space' && now.held_keys.length === 2;
  }));
  const away = { x: fwd.x + 150, y: fwd.y + 300, id: 1 };
  await touch('touchMove', [away, { ...run, id: 2 }]);
  await sleep(200);
  ok('a finger that slides off the button keeps holding', (await held()) === '["KeyW","ShiftLeft"]');
  await touch('touchEnd', [away]);
  ok('lifting one finger releases only its key', await until(async () => (await held()) === '["ShiftLeft"]'));
  await touch('touchEnd', [{ ...run, id: 2 }]);
  ok('lifting the last finger releases everything', await until(async () => (await held()) === '[]'));

  await touch('touchStart', [{ ...fwd, id: 1 }]);
  await until(async () => (await held()) === '["KeyW"]');
  await page.evaluate(() => window.dispatchEvent(new Event('blur')));
  ok('leaving the page releases the key', await until(async () => (await held()) === '[]'));
  await touch('touchEnd', [{ ...fwd, id: 1 }]);

  ok('the keep-awake video plays', await until(() => page.evaluate(() => {
    const video = document.getElementById('awake');
    return !video.paused && video.readyState >= 2 && video.videoWidth > 0;
  })));

  // ---- phone: a toggle ---------------------------------------------------------
  // "Пауза" becomes a toggle for a while: the key goes when the finger lifts,
  // and the button is lit until the next press.
  const demoPath = path.join(dataDir, 'panels', 'demo', 'panel.json');
  const plainDemo = fs.readFileSync(demoPath, 'utf8');
  const withToggle = JSON.parse(plainDemo);
  withToggle.buttons.find((button) => button.id === 'pause').type = 'toggle';
  fs.writeFileSync(demoPath, JSON.stringify(withToggle));
  const lamp = page.locator('.btn.toggle[data-button="pause"]');
  ok('a toggle is drawn unlit', await until(async () => (await lamp.getAttribute('aria-pressed')) === 'false'));
  const pause = await center('pause');
  const presses = async () => (await status()).recent.filter((press) => press.button === 'Пауза' && !press.light).length;
  await touch('touchStart', [{ ...pause, id: 1 }]);
  await sleep(250);
  ok('a toggle waits for the finger to lift', (await presses()) === 0);
  await touch('touchEnd', [{ ...pause, id: 1 }]);
  ok('a toggle presses its key and lights up', await until(async () => (
    (await presses()) === 1 && (await lamp.getAttribute('aria-pressed')) === 'true'
  )));
  await shot(page, 'phone-toggle');
  await touch('touchStart', [{ ...pause, id: 1 }]);
  ok('a long touch puts the light out', await until(async () => (await lamp.getAttribute('aria-pressed')) === 'false'));
  ok('and the phone says that no key was pressed', await until(async () => (
    (await page.locator('#toast').isVisible()) && (await page.locator('#toast').textContent()).includes('клавиша не нажата')
  )));
  ok('the PC lists it apart from the presses', (await status()).recent[0].light === true);
  await touch('touchEnd', [{ ...pause, id: 1 }]);
  await sleep(250);
  ok('and presses no key, during it or after', (await presses()) === 1);
  // A touch that was taken away does nothing: no key, and no change of the light later.
  const untouched = async () => (await presses()) === 1 && (await lamp.getAttribute('aria-pressed')) === 'false';
  await touch('touchStart', [{ ...pause, id: 1 }]);
  await touch('touchCancel', []);
  await sleep(1400);
  ok('a touch the system took away changes nothing', await untouched());
  await touch('touchStart', [{ ...pause, id: 1 }]);
  await page.evaluate(() => window.dispatchEvent(new Event('blur')));
  await sleep(1400);
  await touch('touchEnd', [{ ...pause, id: 1 }]);
  await sleep(250);
  ok('nor does a touch during which the page was left', await untouched());
  await touch('touchStart', [{ ...pause, id: 1 }]);
  await touch('touchEnd', [{ ...pause, id: 1 }]);
  await until(async () => (await lamp.getAttribute('aria-pressed')) === 'true');
  await page.reload();
  await page.waitForSelector('#status.online');
  ok('the PC remembers the light for a phone that connects again',
    await until(async () => (await lamp.getAttribute('aria-pressed')) === 'true'));
  fs.writeFileSync(demoPath, plainDemo);
  ok('the button is plain again', await until(async () => (await page.locator('.btn.toggle').count()) === 0));

  // ---- phone: a macro ----------------------------------------------------------
  // "Пауза" becomes a macro for a while: W is held for long, then Escape.
  const demoOnPc = async () => (await (await fetch(`${editor}/api/panels`)).json()).panels.find((p) => p.id === 'demo');
  const withMacro = JSON.parse(plainDemo);
  Object.assign(withMacro.buttons.find((button) => button.id === 'pause'), {
    type: 'macro', keys: undefined, steps: [{ keys: 'KeyW', hold: 4000 }, { keys: 'Escape' }],
  });
  fs.writeFileSync(demoPath, JSON.stringify({ ...withMacro, format: 2 }));
  const player = page.locator('.btn.macro[data-button="pause"]');
  ok('a macro is drawn with a sign of its own and unlit', await until(async () => (await player.getAttribute('aria-pressed')) === 'false'));
  const tapPause = async () => {
    await touch('touchStart', [{ ...pause, id: 1 }]);
    await touch('touchEnd', [{ ...pause, id: 1 }]);
  };
  await tapPause();
  ok('a macro of a game without a window says why it does not run', await until(async () => (
    (await page.locator('#toast').isVisible()) && (await page.locator('#toast').textContent()).includes('окне своей игры')
  )));
  ok('and presses nothing', (await held()) === '[]');
  fs.writeFileSync(demoPath, JSON.stringify({ ...withMacro, format: 2, window: 'X4.exe' }));
  await until(async () => (await demoOnPc()).window === 'X4.exe');
  writePanel('other', { name: 'Unrelated', buttons: [] });
  await page.waitForSelector('#panel-name.many');
  await sleep(600); // the quiet moment of the phone after a change of the panel is over
  await tapPause();
  ok('a macro lights its button and holds the keys of its step', await until(async () => (
    (await player.getAttribute('aria-pressed')) === 'true' && (await held()) === '["KeyW"]'
  )));
  await shot(page, 'phone-macro');
  // Moving about in the remote itself leaves the macro running.
  await page.locator('#menu-open').tap();
  await sleep(400);
  ok('a macro goes on while the menu of the remote is open',
    (await player.getAttribute('aria-pressed')) === 'true' && (await held()) === '["KeyW"]');
  await page.locator('#menu-close').tap();
  await tapPause();
  ok('after another game is added a second touch still stops the macro immediately', await until(async () => (
    (await player.getAttribute('aria-pressed')) === 'false' && (await held()) === '[]'
  ), 1500));
  fs.renameSync(path.join(dataDir, 'panels', 'other'), path.join(dataDir, 'other'));
  await page.waitForSelector('#panel-name.many', { state: 'detached' });
  // A phone that looks elsewhere ends its macro, like it lets go of a held button.
  await tapPause();
  await until(async () => (await player.getAttribute('aria-pressed')) === 'true' && (await held()) === '["KeyW"]');
  await page.evaluate(() => window.dispatchEvent(new Event('blur')));
  ok('a macro ends when the page of the phone is left', await until(async () => (
    (await player.getAttribute('aria-pressed')) === 'false' && (await held()) === '[]'
  )));
  await sleep(300);
  ok('and the steps that were left are not pressed',
    !(await status()).recent.some((press) => press.keys === 'Esc') && (await held()) === '[]');
  // The tab of another screen of the game does not end a macro either.
  const onScreens = { ...withMacro, format: 2, window: 'X4.exe', screens: ['Полёт', 'Бой'] };
  fs.writeFileSync(demoPath, JSON.stringify(onScreens));
  await page.waitForSelector('#screens button[data-screen="1"]');
  await sleep(600);
  const underTabs = await center('pause'); // the tabs moved the buttons
  const tapUnderTabs = async () => {
    await touch('touchStart', [{ ...underTabs, id: 1 }]);
    await touch('touchEnd', [{ ...underTabs, id: 1 }]);
  };
  await tapUnderTabs();
  await until(async () => (await player.getAttribute('aria-pressed')) === 'true' && (await held()) === '["KeyW"]');
  await page.locator('#screens button[data-screen="1"]').tap();
  await sleep(400);
  ok('a macro goes on when another screen of the game is opened',
    (await page.locator('.btn.macro').count()) === 0 && (await held()) === '["KeyW"]');
  await page.locator('#screens button[data-screen="0"]').tap();
  ok('and its button is still lit on the way back',
    await until(async () => (await player.getAttribute('aria-pressed')) === 'true'));
  await tapUnderTabs();
  await until(async () => (await held()) === '[]');
  fs.writeFileSync(demoPath, plainDemo);
  ok('the button is plain once more', await until(async () => (await page.locator('.btn.macro').count()) === 0));

  // ---- phone: settings of the device -----------------------------------------
  await page.locator('#menu-open').tap();
  await page.waitForSelector('#menu:not([hidden])');
  ok('the phone menu offers full screen', await page.locator('#menu-fullscreen').isVisible());
  ok('vibration is on at first', (await page.locator('#menu-vibration').getAttribute('aria-pressed')) === 'true');
  ok('the menu shows the delay to the PC', await until(async () => /: \d+ мс$/.test(await page.locator('#menu-delay').textContent())));
  await shot(page, 'phone-menu');
  await page.locator('#menu-vibration').tap();
  ok('vibration can be switched off', (await page.locator('#menu-vibration').getAttribute('aria-pressed')) === 'false');
  ok('the choice is remembered on the device', (await page.evaluate(() => localStorage.getItem('gameRemote.vibrate'))) === 'off');
  await page.locator('#menu-vibration').tap();
  await page.locator('#menu-close').tap();
  ok('the menu closes', await page.locator('#menu').isHidden());
  const manifest = await (await fetch(`${remote}/manifest.json`)).json();
  ok('the page has a home screen icon', (await fetch(`${remote}/${manifest.icons[0].src}`)).headers.get('content-type') === 'image/png');

  // ---- phone: landscape -----------------------------------------------------
  await page.setViewportSize({ width: 915, height: 412 });
  await sleep(200);
  const columns = await page.locator('#grid').evaluate((grid) => getComputedStyle(grid).getPropertyValue('--cols').trim());
  ok('landscape puts the six buttons in one row', columns === '6');
  ok('landscape needs no scrolling', await page.evaluate(() => (
    document.documentElement.scrollHeight <= window.innerHeight
    && document.documentElement.scrollWidth <= window.innerWidth
  )));
  await shot(page, 'phone-landscape');
  await page.setViewportSize({ width: 412, height: 915 });

  // ---- panels change on the PC ----------------------------------------------
  await touch('touchStart', [{ ...fwd, id: 1 }]);
  await until(async () => (await held()) === '["KeyW"]');
  writePanel('x4', X4);
  ok('the panel name offers a choice', await until(() => page.locator('#panel-name.many').count()));
  ok('adding another game keeps the key under the finger down', (await held()) === '["KeyW"]');
  await touch('touchEnd', [{ ...fwd, id: 1 }]);
  ok('the same finger still releases it', await until(async () => (await held()) === '[]'));
  await page.locator('#panel-name').tap();
  await page.waitForSelector('#panel-list:not([hidden])');
  await shot(page, 'phone-panel-list');
  await page.locator('#panel-items button', { hasText: 'X4' }).tap();
  ok('the second panel opens', await until(async () => (await page.locator('.btn').count()) === 5));
  await shot(page, 'phone-second-panel');
  const radio = await center('radio');
  await touch('touchStart', [{ ...radio, id: 1 }]);
  await touch('touchEnd', [{ ...radio, id: 1 }]);
  ok('a combo reaches the PC as Ctrl+R', await until(async () => (await status()).recent[0].keys === 'Ctrl+R'));

  writePanel('x4', '{ "name": "X4", "buttons": [ { "id": "a", "keys": "Nope" } ] }');
  ok('a broken panel pauses the controls but keeps the game selector available', await until(async () => (
    await page.locator('#message').isVisible() && await page.locator('#panel-name.many').count() === 1
  )));
  await page.locator('#panel-name').tap();
  await page.locator('#panel-items button', { hasText: 'Демо' }).tap();
  ok('a broken panel file leaves the other panel working', await until(async () => (
    (await page.locator('#panel-name').textContent()) === 'Демо'
  )));

  // ---- PC page --------------------------------------------------------------
  const pc = await browser.newContext({ viewport: { width: 1280, height: 800 }, locale: 'ru-RU', deviceScaleFactor: 2 });
  const desk = await pc.newPage();
  watch(desk, 'pc');
  await desk.goto(editor);
  desk.on('dialog', (dialog) => dialog.accept());
  ok('PC page shows the connected phone', await until(async () => (await desk.locator('#phones').textContent()).includes('1')));
  ok('PC page lists the phone as connected', await until(async () => (
    (await desk.locator('#device-list li.online .device-name').allTextContents()).join() === 'Pixel 7'
  )));
  ok('the QR code folds away once a phone is paired', await desk.locator('#qr').isHidden());
  ok('the editor says that a paired phone opens the remote again without a new pairing',
    (await desk.locator('#reopen-hint').isVisible())
    && (await desk.locator('#reopen-hint').textContent()).includes('удалять устройство не нужно')
    && (await desk.locator('#show-qr').textContent()) === 'Показать QR-код');
  await desk.click('#show-qr');
  ok('the QR code is drawn', await until(() => desk.evaluate(() => document.getElementById('qr').naturalWidth > 0)));
  ok('the address list fits its card', await desk.evaluate(() => (
    document.getElementById('address').getBoundingClientRect().right
    <= document.getElementById('connect').getBoundingClientRect().right
  )));

  // ---- devices: a second one, a used code, rename, remove ---------------------
  await desk.locator('#device-list .device-name').click();
  await desk.keyboard.type('Мой телефон');
  await sleep(1700); // a status refresh must not take the field away
  ok('the name field survives a refresh of the page data', (await desk.locator('#device-list input').count()) === 1);
  await desk.keyboard.press('Enter');
  ok('a device can be renamed', await until(async () => (await status()).devices[0].name === 'Мой телефон'));
  await page.locator('.btn[data-button="map"]').tap();
  ok('the phone keeps working after the rename', await until(async () => (await status()).recent[0].phone === 'Мой телефон'));

  const qrBefore = await desk.locator('#qr').getAttribute('src');
  const secondLink = await pairLink();
  ok('a used code is replaced by a new one', secondLink !== firstLink);
  const tabletContext = await browser.newContext({
    viewport: { width: 800, height: 1100 }, hasTouch: true, isMobile: true, locale: 'ru-RU',
  });
  const tablet = await tabletContext.newPage();
  watch(tablet, 'tablet');
  await tablet.goto(secondLink);
  await tablet.waitForSelector('#status.online');
  ok('a second device pairs with the next code', await until(async () => (await desk.locator('#device-list li.online').count()) === 2));
  ok('the QR code on the PC is redrawn after pairing', await until(async () => (
    (await desk.locator('#qr').getAttribute('src')) !== qrBefore
  )));
  await shot(desk, 'pc-devices', { fullPage: true });

  const lateContext = await browser.newContext({ ...phoneOptions, locale: 'ru-RU' });
  const late = await lateContext.newPage();
  await late.goto(secondLink);
  await late.waitForSelector('#message:not([hidden])');
  ok('a code that was used pairs nobody else', (await late.locator('#message').textContent()).includes('уже использован'));
  ok('a refused device is not in the list', (await status()).devices.length === 2);
  await shot(late, 'phone-used-code');
  await lateContext.close();

  await desk.locator('#device-list li', { hasText: 'Браузер' }).locator('.remove').click();
  ok('a removed device leaves the list', await until(async () => (await status()).devices.length === 1));
  ok('a removed device is told to scan again', await until(async () => (
    (await tablet.locator('#message').textContent()).includes('отключили')
  )));
  ok('a removed device shows no buttons', (await tablet.locator('.btn').count()) === 0);
  await tablet.reload();
  await tablet.waitForSelector('#message:not([hidden])');
  ok('a removed device does not come back after a reload', (await status()).devices.length === 1);
  await tabletContext.close();
  await desk.click('#show-qr');
  ok('PC page shows the broken panel', await until(async () => (await desk.locator('#panel-errors li').count()) === 1));
  ok('PC page lists recent presses', (await desk.locator('#recent li').count()) > 1);

  // ---- editor: a new game with two buttons ----------------------------------
  const saved = () => desk.waitForFunction(() => document.getElementById('save-state').textContent === 'Сохранено');
  const stored = async (id) => (await (await fetch(`${editor}/api/panels`)).json()).panels.find((p) => p.id === id);
  await desk.click('#add-game');
  await desk.waitForFunction(() => document.activeElement?.id === 'game-name');
  await desk.keyboard.type('Elite');
  await desk.click('#add-button');
  await desk.keyboard.type('Связь');
  ok('a button without a key is not saved', (await stored('game')).buttons.length === 0);
  await desk.click('#record');
  await desk.keyboard.down('ControlLeft');
  await desk.keyboard.down('KeyR');
  ok('the shortcut shows while it is recorded', (await desk.locator('#combo').textContent()) === 'Ctrl+R');
  await desk.keyboard.up('KeyR');
  await desk.keyboard.up('ControlLeft');
  await desk.click('#button-type [data-type="hold"]');
  await desk.click('#colors button[data-color="#2f9e62"]');
  await desk.click('#add-button');
  await desk.keyboard.type('Карта');
  await desk.click('#record');
  await desk.keyboard.press('KeyM');
  await saved();
  let game = await stored('game');
  ok('the editor saves by itself', game.name === 'Elite' && game.buttons.length === 2);
  ok('recorded shortcut is stored with modifiers first', game.buttons[0].keys === 'ControlLeft+KeyR'
    && game.buttons[0].type === 'hold' && game.buttons[0].color === '#2f9e62' && game.buttons[1].keys === 'KeyM');
  ok('preview is drawn by the same code as the phone', (await desk.locator('#preview .btn.hold .label').textContent()) === 'Связь');

  // A toggle and the state it starts with.
  ok('only a toggle offers a start state', await desk.locator('#toggle-on-field').isHidden());
  await desk.click('#button-type [data-type="toggle"]');
  await desk.check('#toggle-on');
  await saved();
  ok('a toggle that starts on is saved so', (await stored('game')).buttons[1].type === 'toggle'
    && (await stored('game')).buttons[1].on === true);
  ok('the preview shows it lit', (await desk.locator('#preview .btn.toggle[aria-pressed="true"]').count()) === 1);
  await desk.uncheck('#toggle-on');
  await saved();
  const inFile = JSON.parse(fs.readFileSync(path.join(dataDir, 'panels', 'game', 'panel.json'), 'utf8')).buttons[1];
  ok('a toggle that starts off has nothing about it in the file', inFile.type === 'toggle' && !('on' in inFile));
  await shot(desk, 'pc-editor-toggle', { fullPage: true });

  // A macro: steps in place of the one shortcut.
  const fileOfGame = () => JSON.parse(fs.readFileSync(path.join(dataDir, 'panels', 'game', 'panel.json'), 'utf8'));
  ok('only a macro shows steps', await desk.locator('#steps-field').isHidden());
  await desk.click('#button-type [data-type="macro"]');
  ok('the keys of the button become the first step of the macro',
    (await desk.locator('#step-list li .keys').allTextContents()).join() === 'M');
  ok('a macro in a game without a window says that it will not work', await desk.locator('#macro-window-hint').isVisible());
  await desk.locator('#step-list li input[data-field="wait"]').fill('9000');
  await desk.locator('#step-list li input[data-field="wait"]').blur(); // the typing is over
  ok('a step waits no longer than the PC takes, and its field shows that',
    (await desk.locator('#step-list li input[data-field="wait"]').inputValue()) === '5000');
  await desk.locator('#step-list li input[data-field="wait"]').fill('300');
  await desk.click('#add-step');
  ok('a new step waits for its keys', (await desk.locator('#step-list li[aria-current="true"] .keys.missing').count()) === 1);
  await desk.click('#record');
  await desk.keyboard.press('Enter');
  await desk.locator('#step-list li').nth(1).locator('input[data-field="hold"]').fill('200');
  await saved();
  await until(() => fileOfGame().buttons[1].steps?.length === 2 && fileOfGame().buttons[1].steps[1].hold === 200);
  const macroInFile = fileOfGame().buttons[1];
  ok('a macro is saved with its steps and without keys of its own', macroInFile.type === 'macro' && !('keys' in macroInFile)
    && JSON.stringify(macroInFile.steps) === JSON.stringify([{ keys: 'KeyM', wait: 300 }, { keys: 'Enter', hold: 200 }]));
  ok('the file says a format that has macros', fileOfGame().format >= 2);
  ok('the list of buttons names the number of steps',
    (await desk.locator('#button-list li[aria-current="true"] .keys').textContent()).includes('2'));
  ok('the preview marks a macro', (await desk.locator('#preview .btn.macro').count()) === 1);
  await shot(desk, 'pc-editor-macro', { fullPage: true });
  // The list of presses and the footer keep their shape with long texts and two boxes.
  // The PC is made to list a long touch and a macro it stopped: their lines are the longest.
  const longLines = [
    { light: true, stopped: false, ok: true, reason: null },
    { light: false, stopped: true, ok: false, reason: 'not_focused' },
  ].map((kind) => ({
    time: 0, phone: 'Pixel 7', panel: 'Star Citizen', button: 'Фары', keys: 'L', type: 'toggle', ...kind,
  }));
  await desk.route(/\/api\/status$/, async (route) => {
    const response = await route.fetch();
    const answer = await response.json();
    await route.fulfill({ response, json: { ...answer, recent: [...longLines, ...answer.recent] } });
  });
  ok('the PC page tells a long touch and a stopped macro from a press', await until(async () => {
    const lines = (await desk.locator('#recent li .result').allTextContents()).join(' | ');
    return lines.includes('сменилась только подсветка') && lines.includes('макрос прерван: Окно игры не активно');
  }));
  await shot(desk, 'pc-recent-long', { fullPage: true });
  const pressList = await desk.evaluate(() => [...document.querySelectorAll('#recent li')].map((li) => {
    const [what, result] = li.children;
    const line = parseFloat(getComputedStyle(what).fontSize) * 1.6;
    return {
      squeezed: what.getBoundingClientRect().height > 2.2 * line,
      below: result.getBoundingClientRect().top >= what.getBoundingClientRect().bottom - 2,
    };
  }));
  ok('a long outcome goes under the name of the press and does not squeeze it',
    pressList.some((press) => press.below) && !pressList.some((press) => press.squeezed), JSON.stringify(pressList));
  await desk.unrouteAll({ behavior: 'wait' });
  ok('the boxes and the buttons of the footer stand in one line', await desk.evaluate(() => {
    const boxes = document.querySelector('footer .checks').getBoundingClientRect();
    const quit = document.getElementById('quit').getBoundingClientRect();
    const under = document.getElementById('autostart-field').getBoundingClientRect().top
      > document.getElementById('check-updates').getBoundingClientRect().top;
    return under && quit.top < boxes.bottom && quit.bottom > boxes.top;
  }));
  // Fonts differ from one system to another, and a footer that is wider by a word wraps on some.
  ok('the link to the licences stands under the version and takes no width of the footer', await desk.evaluate(() => {
    const version = document.getElementById('version').getBoundingClientRect();
    const link = document.querySelector('footer .about a').getBoundingClientRect();
    const about = document.querySelector('footer .about').getBoundingClientRect();
    return link.top >= version.bottom && about.width <= Math.max(version.width, link.width) + 1;
  }));
  // The steps change places, and one of them goes away.
  await desk.locator('#step-list li').nth(1).locator('button', { hasText: '↑' }).click();
  ok('a step moves up', (await desk.locator('#step-list li .keys').allTextContents()).join() === 'Enter,M');
  await desk.locator('#step-list li').first().locator('button', { hasText: '×' }).click();
  ok('a step is removed', (await desk.locator('#step-list li .keys').allTextContents()).join() === 'M');
  ok('the last step cannot be removed', await desk.locator('#step-list li button', { hasText: '×' }).isDisabled());
  await saved();
  // Back to a plain button: it takes the keys its first step has now.
  await desk.click('#record');
  await desk.keyboard.press('KeyN');
  await desk.click('#button-type [data-type="tap"]');
  await saved();
  await until(async () => (await stored('game')).buttons[1].type === 'tap');
  ok('a macro turned into a plain button leaves it the keys of its first step',
    (await stored('game')).buttons[1].keys === 'KeyN');
  await desk.click('#record');
  await desk.keyboard.press('KeyM');
  await saved();
  await desk.click('#button-type [data-type="tap"]');
  await saved();

  await desk.locator('#button-list li').nth(1).locator('.move button').first().click();
  await desk.click('#columns-less');
  await saved();
  game = await stored('game');
  ok('order and columns are saved', game.buttons[0].label === 'Карта' && game.columns === 2);

  await desk.locator('#preview .btn', { hasText: 'Связь' }).click();
  await desk.click('#manual summary');
  await desk.check('#manual input[data-mod="ShiftLeft"]');
  await desk.selectOption('#manual-key', 'F5');
  await saved();
  ok('a shortcut can be chosen by hand', (await stored('game')).buttons[1].keys === 'ControlLeft+ShiftLeft+F5');
  ok('the Pause key is among the keys to choose from',
    (await desk.locator('#manual-key option[value="Pause"]').count()) === 1);

  // The description of a game, for those who choose it as a set.
  await desk.fill('#game-about', '  Полёт\nи бой.  ');
  await saved();
  ok('a game has a description, kept as one paragraph', (await stored('game')).about === 'Полёт и бой.');
  await desk.locator('#game-about').blur();
  ok('and the field shows it as it is kept, once the typing is over',
    (await desk.locator('#game-about').inputValue()) === 'Полёт и бой.');
  await desk.fill('#game-about', '');
  await saved();
  ok('and a description that was cleared leaves the file', !('about' in fileOfGame()));

  await desk.click('#window-choose');
  ok('open windows are offered for the game', await until(async () => (await desk.locator('#window-list button').count()) === 2));
  await shot(desk, 'pc-window-choice', { fullPage: true });
  await desk.locator('#window-list button[data-exe="X4.exe"]').click();
  await saved();
  ok('the chosen window is saved with the game', (await stored('game')).window === 'X4.exe');
  ok('the game card names the program', (await desk.locator('#window-name').textContent()) === 'X4.exe');
  await shot(desk, 'pc-editor', { fullPage: true });

  // The phone got all of it without a reload.
  ok('the phone offers the new game', await until(() => page.locator('#panel-name.many').count()));
  await page.locator('#panel-name').tap();
  await page.locator('#panel-items button', { hasText: 'Elite' }).tap();
  ok('the phone shows the new buttons in the new order', await until(async () => (
    (await page.locator('.btn .label').allTextContents()).join() === 'Карта,Связь'
  )));
  ok('the phone uses the new column count', (await page.locator('#grid').evaluate((grid) => getComputedStyle(grid).getPropertyValue('--cols').trim())) === '2');
  await page.locator('.btn', { hasText: 'Карта' }).tap();
  ok('a button made in the editor presses its key', await until(async () => (await status()).recent[0].keys === 'M'));

  // ---- screens: the buttons of one game in groups -----------------------------
  const labels = (view, grid) => view.locator(`${grid} .btn .label`).allTextContents().then((all) => all.join());
  await desk.click('#add-screen');
  ok('the buttons made so far become the first screen',
    (await desk.locator('#screen-tabs button').allTextContents()).join() === 'Экран 1,Экран 2');
  await desk.keyboard.type('Бой'); // the name of the new screen is selected, ready to be replaced
  await desk.click('#add-button');
  await desk.keyboard.type('Огонь');
  await desk.click('#record');
  await desk.keyboard.press('KeyG');
  await saved();
  game = await stored('game');
  ok('a new button lands on the open screen', game.screens.join() === 'Экран 1,Бой'
    && game.buttons.map((button) => button.screen).join() === '0,0,1');
  ok('the editor shows one screen at a time', (await labels(desk, '#preview')) === 'Огонь'
    && (await desk.locator('#button-list li').count()) === 1);
  ok('the phone gets a tab for every screen', await until(async () => (
    (await page.locator('#screens button').allTextContents()).join() === 'Экран 1,Бой'
  )));
  ok('the phone stays on the first screen', (await labels(page, '#grid')) === 'Карта,Связь');

  // A second finger switches the screen while the first one holds a button.
  const link = await center(game.buttons[1].id);
  const tabBox = await page.locator('#screens button').nth(1).boundingBox();
  const tab = { x: Math.round(tabBox.x + tabBox.width / 2), y: Math.round(tabBox.y + tabBox.height / 2) };
  await touch('touchStart', [{ ...link, id: 1 }]);
  await until(async () => (await held()) !== '[]');
  await touch('touchStart', [{ ...link, id: 1 }, { ...tab, id: 2 }]);
  ok('a touch on a tab shows the other screen', await until(async () => (await labels(page, '#grid')) === 'Огонь'));
  ok('a button held on the screen that went away is released', await until(async () => (await held()) === '[]'));
  await touch('touchEnd', []);
  await page.locator('.btn', { hasText: 'Огонь' }).tap();
  ok('a button of the second screen presses its key', await until(async () => (await status()).recent[0].keys === 'G'));
  await shot(page, 'phone-screens');
  await shot(desk, 'pc-editor-screens', { fullPage: true });
  await page.reload();
  await page.waitForSelector('#status.online');
  ok('the phone remembers the screen of the game', await until(async () => (await labels(page, '#grid')) === 'Огонь'));

  await desk.selectOption('#button-screen', '0');
  await saved();
  ok('a button moves to another screen', (await stored('game')).buttons.every((button) => button.screen === 0)
    && (await labels(desk, '#preview')) === 'Карта,Связь,Огонь');
  ok('the phone says that a screen is empty', await until(async () => (
    (await page.locator('#message').textContent()).includes('На этом экране')
  )));
  await desk.locator('#screen-tabs button', { hasText: 'Бой' }).click();
  await desk.click('#delete-screen');
  await saved();
  ok('with one screen left the game has no screens again', (await stored('game')).screens.length === 0
    && await desk.locator('#screen-tabs').isHidden());
  ok('and the phone shows all the buttons without tabs', await until(async () => (
    (await labels(page, '#grid')) === 'Карта,Связь,Огонь' && await page.locator('#screens').isHidden()
  )));
  await desk.locator('#button-list li', { hasText: 'Огонь' }).click();
  await desk.click('#delete-button');
  await saved();

  // ---- editor: pictures ----------------------------------------------------
  const pick = async (buttonId, file) => {
    const [chooser] = await Promise.all([desk.waitForEvent('filechooser'), desk.click(buttonId)]);
    await chooser.setFiles(file);
  };
  await desk.locator('#button-list li', { hasText: 'Связь' }).click();
  await pick('#image-choose', { name: 'photo.png', mimeType: 'image/png', buffer: png(1200, 800, [200, 60, 60]) });
  ok('the picture is saved into the panel', await until(async () => /^img-[0-9a-f]{12}\.webp$/.test((await stored('game')).buttons[1].image || '')));
  const picture = (await stored('game')).buttons[1].image;
  const size = await desk.evaluate(async (url) => {
    const image = new Image();
    image.src = url;
    await image.decode();
    return [image.naturalWidth, image.naturalHeight];
  }, `/panel-files/game/${picture}`);
  ok('a big picture is shrunk before upload', size.join('x') === '512x341', size.join('x'));
  ok('the preview shows the picture', await until(() => desk.locator('#preview .btn.has-image img').evaluate((img) => img.naturalWidth > 0)));
  ok('the phone shows the picture', await until(() => page.locator('.btn.has-image img').evaluate((img) => img.naturalWidth > 0)));
  ok('the label stays readable over the picture', (await page.locator('.btn.has-image .label').textContent()) === 'Связь');
  await shot(page, 'phone-picture');

  await pick('#cover-choose', { name: 'cover.png', mimeType: 'image/png', buffer: png(300, 300, [40, 120, 220]) });
  ok('the cover is saved', await until(async () => Boolean((await stored('game')).cover)));
  await until(() => page.locator('#panel-name.many').count());
  await page.locator('#panel-name').tap();
  ok('the phone shows the cover in the list of games', await until(() => page.locator('#panel-items img').evaluate((img) => img.naturalWidth > 0)));
  await shot(page, 'phone-covers');
  await page.locator('#panel-items button', { hasText: 'Elite' }).tap();

  await pick('#image-choose', { name: 'notes.txt', mimeType: 'text/plain', buffer: Buffer.from('not a picture') });
  ok('a file that is not a picture is refused with a reason', await until(async () => (
    (await desk.locator('#save-state').textContent()).includes('PNG')
  )));
  ok('the old picture stays after a refused file', (await stored('game')).buttons[1].image === picture);
  await shot(desk, 'pc-editor-picture', { fullPage: true });

  // ---- a button put together of a tile and a sign ----------------------------
  const drawn = (view, grid) => view.evaluate((selector) => (
    [...document.querySelectorAll(`${selector} .btn`)].map((button) => {
      const shape = button.querySelector('.sign span');
      const style = shape && getComputedStyle(shape);
      const edge = (node) => node.getBoundingClientRect();
      return {
        tile: /img-[0-9a-f]{12}/.test(getComputedStyle(button).backgroundImage),
        whole: getComputedStyle(button).backgroundSize === '100% 100%',
        picture: Boolean(button.querySelector('img')),
        sign: style ? (style.maskImage || style.webkitMaskImage) : '',
        color: style ? style.backgroundColor : '',
        glow: shape ? getComputedStyle(shape.parentElement).filter : '',
        above: shape ? edge(shape).bottom <= edge(button.querySelector('.label')).bottom
          && edge(shape).width > edge(button).width / 3 : null,
      };
    })
  ), grid);
  const setColor = (id, value) => desk.locator(id).evaluate((input, color) => {
    input.value = color;
    input.dispatchEvent(new Event('input', { bubbles: true }));
  }, value);
  const shownSigns = () => desk.locator('#sign-groups button:visible').evaluateAll(
    (all) => all.map((choice) => choice.dataset.sign),
  );
  // Pixels, not styles: the sign of the first button is there, and it is a
  // shape and not a filled square. A shape that did not load paints nothing.
  const painted = async (view, grid) => {
    const sign = view.locator(`${grid} .btn .sign`).first();
    const with_ = async (property, value) => {
      const shape = sign.locator('span');
      await shape.evaluate((node, [name, set]) => node.style.setProperty(name, set, 'important'), [property, value]);
      const picture = await sign.screenshot();
      await shape.evaluate((node, name) => node.style.removeProperty(name), property);
      return picture;
    };
    const [drawn_, hidden, square] = [
      await sign.screenshot(), await with_('visibility', 'hidden'), await with_('mask-image', 'none'),
    ];
    return !drawn_.equals(hidden) && !drawn_.equals(square) && !hidden.equals(square);
  };

  // The game gets a tile, and its signs a colour and a glow.
  await pick('#tile-choose', { name: 'tile.png', mimeType: 'image/png', buffer: png(64, 64, [20, 40, 60]) });
  ok('the tile is saved into the panel', await until(async () => /^img-[0-9a-f]{12}\./.test((await stored('game')).tile || '')));
  await setColor('#sign-color', '#dcfaff');
  ok('the glow has no colour to pick while it is off', await desk.locator('#sign-glow').isDisabled());
  await desk.check('#sign-glow-on');
  ok('the colour and the glow of the signs are saved', await until(async () => {
    const game = await stored('game');
    return game.sign_color === '#dcfaff' && game.sign_glow === '#46d7ff';
  }));
  ok('the colour of the glow has a name for who cannot see it',
    (await desk.locator('#sign-glow').getAttribute('aria-label')) === 'Свечение при нажатии');
  // Another game does not inherit the glow of the one that was shown before it.
  await setColor('#sign-glow', '#ff0000');
  await until(async () => (await stored('game')).sign_glow === '#ff0000');
  await desk.locator('#game-list button', { hasText: 'Демо' }).click();
  ok('a game without a glow offers the usual colour for it, not the one of another game',
    (await desk.locator('#sign-glow').inputValue()) === '#46d7ff'
    && await desk.locator('#sign-glow').isDisabled() && !(await desk.locator('#sign-glow-on').isChecked()));
  await desk.locator('#game-list button', { hasText: 'Elite' }).click();
  ok('and the game shows its own again', (await desk.locator('#sign-glow').inputValue()) === '#ff0000');
  await setColor('#sign-glow', '#46d7ff');
  await until(async () => (await stored('game')).sign_glow === '#46d7ff');
  // The game has a glow now, and its buttons no signs yet: such a button has
  // nothing to glow with, so it still answers a finger by growing brighter.
  await until(() => page.locator('#grid.glow').count());
  const signlessLook = await pressedLook(page.locator('#grid .btn').first());
  ok('a button without a sign grows brighter under a finger also in a game with a glow',
    signlessLook.button === 'brightness(1.35)', JSON.stringify(signlessLook));

  // The first button gets a sign of the library: found by a word, in either language.
  await desk.locator('#button-list li').first().click();
  ok('the page says that the tile covers the colour of the button', await desk.locator('#color-hint').isVisible());
  await desk.click('#sign-choose');
  await until(async () => (await shownSigns()).length > 0);
  const allSigns = await shownSigns();
  ok('the window lists the signs of the program by groups',
    allSigns.length > 300 && (await desk.locator('#sign-groups h3').count()) === 13, String(allSigns.length));
  await desk.fill('#sign-search', 'шасси');
  ok('a sign is found by its name', (await shownSigns()).join() === 'sc-landing-gear', (await shownSigns()).join());
  ok('the groups without a found sign are hidden', (await desk.locator('#sign-groups h3:visible').count()) === 1);
  await desk.fill('#sign-search', 'самолет');
  ok('a word typed with "е" finds the sign whose name has "ё"', (await shownSigns()).join() === 'airplane', (await shownSigns()).join());
  await desk.fill('#sign-search', 'Landing GEAR');
  ok('and by its name in the other language', (await shownSigns()).join() === 'sc-landing-gear');
  await desk.fill('#sign-search', 'star citizen');
  ok('the name of a group finds its signs', (await shownSigns()).length === 18);
  await desk.fill('#sign-search', 'нет такого значка');
  ok('a search that finds nothing says what to do',
    (await shownSigns()).length === 0 && await desk.locator('#sign-none').isVisible());
  await shot(desk, 'pc-signs-none');
  await desk.fill('#sign-search', 'питание');
  await shot(desk, 'pc-signs-search');
  await desk.fill('#sign-search', '');
  await shot(desk, 'pc-signs');
  await desk.locator('#sign-groups button[data-sign="power"]').click();
  ok('the chosen sign is saved and the window is gone', await until(async () => (
    (await stored('game')).buttons[0].sign === 'power' && !(await desk.locator('#sign-dialog').isVisible())
  )));
  ok('the button shows its sign next to the choice',
    (await desk.locator('#sign-thumb .sign-shape').evaluate((shape) => shape.style.getPropertyValue('--sign'))).includes('power.svg')
    && await desk.locator('#sign-remove').isVisible());
  await desk.click('#sign-choose');
  ok('the window marks the sign the button has',
    (await desk.locator('#sign-groups button[aria-pressed="true"]').getAttribute('data-sign')) === 'power');
  ok('the window and its search have names for who cannot see them', await desk.evaluate(() => (
    document.getElementById(document.getElementById('sign-dialog').getAttribute('aria-labelledby')).textContent
  )) === 'Выбрать значок' && Boolean(await desk.locator('#sign-search').getAttribute('aria-label')));
  await desk.keyboard.press('Escape');
  ok('Escape closes the window and keeps the sign', !(await desk.locator('#sign-dialog').isVisible())
    && (await stored('game')).buttons[0].sign === 'power');
  // A sign from the end of the list: the window opens where it stands.
  const inSight = () => desk.evaluate(() => {
    const list = document.getElementById('sign-groups').getBoundingClientRect();
    const mark = document.querySelector('#sign-groups button[aria-pressed="true"]').getBoundingClientRect();
    const top = document.getElementById('sign-groups').scrollTop;
    return { top, seen: mark.top >= list.top - 1 && mark.bottom <= list.bottom + 1, mark: [mark.top, mark.bottom], list: [list.top, list.bottom] };
  });
  await desk.click('#sign-choose');
  await desk.locator('#sign-groups button[data-sign="sc-dance"]').click();
  await until(async () => (await stored('game')).buttons[0].sign === 'sc-dance');
  await desk.click('#sign-choose');
  ok('the window opens at the sign the button has, also at the end of the list',
    (await inSight()).top > 0 && (await inSight()).seen, JSON.stringify(await inSight()));
  await desk.fill('#sign-search', 'питание');
  await desk.locator('#sign-groups button[data-sign="power"]').click();
  await until(async () => (await stored('game')).buttons[0].sign === 'power');
  await desk.click('#sign-choose');
  ok('and at the top when the sign is at the top',
    (await inSight()).top === 0 && (await inSight()).seen, JSON.stringify(await inSight()));
  await desk.keyboard.press('Escape');

  // The button with a picture gets a sign of its own: a picture with a clear background.
  await desk.locator('#button-list li', { hasText: 'Связь' }).click();
  ok('a button without a sign has nothing to remove', await desk.locator('#sign-remove').isHidden());
  ok('a button with a picture is not told about the tile: its picture covers the colour', await desk.locator('#color-hint').isHidden());
  await pick('#sign-own', { name: 'photo.png', mimeType: 'image/png', buffer: png(64, 64, [255, 255, 255]) });
  ok('a picture without a clear background is refused as a sign, with a reason', await until(async () => (
    (await desk.locator('#save-state').textContent()).includes('прозрачн')
  )));
  ok('and the button stays without a sign', !(await stored('game')).buttons[1].sign);
  await pick('#sign-own', { name: 'nothing.png', mimeType: 'image/png', buffer: png(64, 64, [255, 255, 255], 0) });
  ok('a picture that is clear all over is refused too, with its own reason', await until(async () => (
    (await desk.locator('#save-state').textContent()).includes('целиком')
  )));
  // A shape of 100 x 80 in the middle of a clear picture of 200 x 200.
  const withMargins = png(200, 200, [255, 255, 255], 0, [50, 60, 150, 140]);
  await pick('#sign-own', { name: 'shape.png', mimeType: 'image/png', buffer: withMargins });
  ok('a sign of one\'s own is saved into the panel', await until(async () => (
    /^img-[0-9a-f]{12}\.(webp|png)$/.test((await stored('game')).buttons[1].sign || '')
  )));
  const ownSign = (await stored('game')).buttons[1].sign;
  const ownSize = await desk.evaluate(async (url) => {
    const image = new Image();
    image.src = url;
    await image.decode();
    return [image.naturalWidth, image.naturalHeight];
  }, `/panel-files/game/${ownSign}`);
  ok('the clear margins of the picture give way to the margin the signs of the program have',
    ownSize.join('x') === '120x100', ownSize.join('x'));

  for (const [name, view, grid] of [['the phone', page, '#grid'], ['the preview', desk, '#preview']]) {
    await until(async () => (await drawn(view, grid)).filter((button) => button.sign).length === 2);
    const buttons = await drawn(view, grid);
    const [library, own] = [buttons[0], buttons.find((button) => button.picture)];
    ok(`${name} draws a sign of the library in the colour of the panel, without a glow while it rests`,
      library.sign.includes('/shared/signs/power.svg') && library.color === 'rgb(220, 250, 255)'
      && library.glow === 'none' && library.above, JSON.stringify(library));
    ok(`${name} lays the whole tile under the button that has no picture`,
      library.tile && library.whole && !own.tile, JSON.stringify([library, own]));
    ok(`${name} paints the sign: a shape, not a square and not nothing`, await painted(view, grid));
    ok(`${name} draws a sign of the panel's own over the picture of its button`,
      own.sign.includes(`/panel-files/game/${ownSign}`) && own.above, JSON.stringify(own));
    ok(`${name} is given the sign`, await view.evaluate(async () => (await fetch('/shared/signs/power.svg')).ok));
  }
  await shot(page, 'phone-signs');
  await shot(desk, 'pc-editor-signs', { fullPage: true });

  // All of it is taken away again.
  await desk.click('#sign-remove');
  await desk.locator('#button-list li').first().click();
  await desk.click('#sign-remove');
  await desk.click('#tile-remove');
  ok('without a tile the colour of the button needs no word', await desk.locator('#color-hint').isHidden());
  await desk.uncheck('#sign-glow-on');
  await setColor('#sign-color', '#ffffff');
  ok('a panel that lost its tile and signs is saved without them', await until(async () => {
    const game = fileOfGame();
    return !('tile' in game) && !('sign_color' in game) && !('sign_glow' in game)
      && game.buttons.every((button) => !('sign' in button));
  }));
  ok('and is drawn plain again', await until(async () => (
    (await drawn(page, '#grid')).every((button) => !button.sign && !button.tile)
    && (await drawn(desk, '#preview')).every((button) => !button.sign && !button.tile)
  )));

  // ---- a button of more than one cell ----------------------------------------
  // The game has two columns and two buttons. The first one is made two cells
  // wide and two high: it takes two rows whole, and the other stands under it.
  const cells = (side, count) => desk.locator(`#button-size [data-side="${side}"] button`).nth(count - 1);
  const pressed = async (choice) => (await choice.getAttribute('aria-pressed')) === 'true';
  // Twice the small button and the gap between two cells, across and down.
  const large = async (view, grid, square) => {
    const { grid: area, buttons: [big, small] } = await tiles(view, grid);
    const near = (a, b) => Math.abs(a - b) < 1.5;
    const gap = await view.locator(grid).evaluate((node) => parseFloat(getComputedStyle(node).columnGap));
    return near(big.width, small.width * 2 + gap) && near(big.height, small.height * 2 + gap)
      && small.top >= big.bottom + gap - 1.5
      && small.bottom <= area.bottom + 1 && big.right <= area.right + 1
      && (!square || (near(small.width, small.height) && near(big.width, big.height)));
  };
  await desk.locator('#button-list li').first().click();
  ok('a button takes one cell until it is told otherwise',
    await pressed(cells('width', 1)) && await pressed(cells('height', 1)));
  ok('the choices of the size are named by what they set',
    (await desk.getByRole('group', { name: 'Ширина' }).getByRole('button').count()) === 4
    && (await desk.getByRole('group', { name: 'Высота' }).getByRole('button').count()) === 4);
  await cells('width', 2).click();
  await cells('height', 2).click();
  ok('the editor shows the size it was given', await pressed(cells('width', 2)) && await pressed(cells('height', 2))
    && !(await pressed(cells('width', 1))));
  ok('the size of a button is saved into the panel', await until(() => {
    const [first, second] = fileOfGame().buttons;
    return first.width === 2 && first.height === 2 && !('width' in second) && !('height' in second);
  }));
  ok('and the file says a format that has such buttons', fileOfGame().format >= 4);
  for (const [name, view, grid] of [['the phone', page, '#grid'], ['the preview', desk, '#preview']]) {
    ok(`${name} draws the button over two cells across and two down`, await until(() => large(view, grid)));
  }
  await shot(page, 'phone-large-button');
  await desk.locator('#shape [data-shape="square"]').click();
  for (const [name, view, grid] of [['the phone', page, '#grid'], ['the preview', desk, '#preview']]) {
    ok(`${name} keeps it a square of four cells where the buttons are square`,
      await until(async () => (await view.locator(`${grid}.square`).count()) === 1 && large(view, grid, true)));
  }
  await desk.locator('#shape [data-shape="fill"]').click();
  await until(() => page.locator('#grid:not(.square)').count());
  // A button wider than the panel has columns is as wide as the panel. The
  // phone draws the panel anew when it changes: the mark tells that it did.
  await page.locator('#grid .btn').first().evaluate((button) => { button.dataset.before = 'yes'; });
  await cells('width', 4).click();
  ok('a width of more cells than the panel has columns is saved as it is',
    await until(() => fileOfGame().buttons[0].width === 4));
  ok('the phone draws such a button as wide as the panel', await until(async () => (
    (await page.locator('#grid [data-before]').count()) === 0 && large(page, '#grid')
  )));
  ok('and so does the preview', await large(desk, '#preview'));
  // On its side the panel has twice the columns, four, and the button all of
  // them, also where the buttons are square: the other one is a cell under it.
  await cells('height', 1).click();
  await desk.locator('#shape [data-shape="square"]').click();
  await desk.click('#rotate');
  const { buttons: [bar, cell] } = await tiles(desk, '#preview');
  const between = await desk.locator('#preview').evaluate((node) => parseFloat(getComputedStyle(node).columnGap));
  ok('on its side a square panel keeps the button four cells wide',
    Math.abs(bar.width - (cell.width * 4 + between * 3)) < 1.5 && Math.abs(bar.height - cell.height) < 1.5
    && Math.abs(cell.width - cell.height) < 1.5 && cell.top > bar.bottom, JSON.stringify([bar, cell]));
  await desk.click('#rotate');
  await desk.locator('#shape [data-shape="fill"]').click();
  await cells('width', 1).click();
  ok('a button that is one cell again is saved without a size', await until(() => (
    fileOfGame().buttons.every((button) => !('width' in button) && !('height' in button))
  )));
  ok('and stands next to the other one again', await until(async () => {
    const { buttons: [first, second] } = await tiles(page, '#grid');
    return Math.abs(first.top - second.top) < 1 && Math.abs(first.width - second.width) < 1;
  }));

  // ---- the voice of a button --------------------------------------------------
  // A button has a command that presses it by voice, and answers of the program.
  const voiced = () => fileOfGame().buttons[0];
  await desk.locator('#button-list li').first().click();
  await desk.locator('#voice summary').click();
  ok('an empty command shows what is said without it: the label',
    (await desk.locator('#voice-command').getAttribute('placeholder')) === 'карта'
    && (await desk.locator('#voice-reply').getAttribute('placeholder')) === 'Карта');
  ok('a button that is no toggle has one answer', await desk.locator('#voice-reply-off-field').isHidden()
    && (await desk.locator('#voice-reply-label').textContent()) === 'Ответ программы');
  ok('a game with a window is not told that the voice needs one', await desk.locator('#voice-window-hint').isHidden());
  await desk.fill('#voice-command', '[открыть;]карта');
  await desk.fill('#voice-reply', 'Карта открыта;Открываю карту');
  ok('the command and the answers of a button are saved as they are written', await until(() => (
    voiced().voice === '[открыть;]карта' && voiced().reply === 'Карта открыта;Открываю карту'
  )));
  ok('and the file says the format of this program', fileOfGame().format === 8);
  ok('a command that is written right has nothing said against it',
    await desk.locator('#voice-error').isHidden() && (await desk.locator('#voice-advice li').count()) === 0);
  await desk.fill('#voice-command', '[открыть карта');
  ok('a command with a bracket left open is said to be wrong', await desk.locator('#voice-error').isVisible());
  ok('and is kept out of the file, which stays whole', await until(() => !('voice' in voiced()) && voiced().reply));
  await desk.fill('#voice-command', '[а;б][в;г][д;е][ж;з][и;к]');
  ok('a command that stands for too many phrases is said to be so',
    (await desk.locator('#voice-error').textContent()).includes('24'));
  await desk.fill('#button-label', 'Карта мира');
  ok('and is kept out of the file, which takes the other changes', await until(() => (
    voiced().label === 'Карта мира' && !('voice' in voiced())
  )));
  await desk.fill('#button-label', 'Карта');
  await desk.fill('#voice-command', 'связь');
  ok('the editor warns of a command that another button has', await until(async () => (
    (await desk.locator('#voice-advice').textContent()).includes('Та же команда у кнопки «Связь»')
  )));
  await desk.fill('#voice-command', 'карта 2');
  ok('and of a number written in figures, in place of the warning before', await until(async () => {
    const said = await desk.locator('#voice-advice').textContent();
    return said.includes('цифрами') && !said.includes('Связь');
  }));
  await desk.locator('#button-type [data-type="toggle"]').click();
  ok('a toggle has an answer for turning off too', await desk.locator('#voice-reply-off-field').isVisible()
    && (await desk.locator('#voice-reply-label').textContent()) === 'Ответ при включении');
  await desk.fill('#voice-reply-off', 'Карта закрыта');
  ok('which is saved with it', await until(() => voiced().reply_off === 'Карта закрыта'));
  ok('and two commands that tell it what to be', await desk.locator('#voice-turn-fields').isVisible());
  await desk.fill('#voice-turn-on', 'открыть карту');
  await desk.fill('#voice-turn-off', 'открыть карту;закрыть карту');
  ok('which are saved with it too', await until(() => (
    voiced().voice_on === 'открыть карту' && voiced().voice_off === 'открыть карту;закрыть карту'
  )));
  ok('the editor warns of a phrase that stands in both', await until(async () => (
    (await desk.locator('#voice-advice').textContent()).includes('в обеих командах')
  )));
  await desk.fill('#voice-turn-off', '[закрыть карту');
  ok('one that is written wrong is kept back, and the editor says what is wrong', await until(async () => (
    !('voice_off' in voiced()) && await desk.locator('#voice-error').isVisible()
  )));
  await desk.fill('#voice-turn-off', 'закрыть карту');
  ok('and saved when it is right', await until(() => voiced().voice_off === 'закрыть карту'));
  await desk.locator('#button-type [data-type="tap"]').click();
  ok('a button that is a toggle no more keeps one answer in the file', await until(() => (
    !('reply_off' in voiced()) && voiced().reply === 'Карта открыта;Открываю карту'
    && !('voice_on' in voiced()) && !('voice_off' in voiced())
  )));
  // ---- a command is checked by voice ------------------------------------------
  ok('a command cannot be checked while the program does not listen',
    (await desk.locator('#voice-check-start').isDisabled()) && await desk.locator('#voice-check-off').isVisible());
  // The PC of this check hears nothing: what it would say is made up here.
  let checkedOnPc = null;
  const tries = [];
  await desk.route('**/api/status', async (route) => {
    const response = await route.fetch();
    const status = await response.json();
    status.voice.state = 'ready';
    await route.fulfill({ response, json: status });
  });
  await desk.route('**/api/voice/check', async (route) => {
    const request = route.request();
    if (request.method() === 'POST') checkedOnPc = request.postDataJSON();
    if (request.method() === 'DELETE') checkedOnPc = null;
    const button = checkedOnPc && [checkedOnPc.panel, checkedOnPc.button];
    await route.fulfill({ json: { button, state: 'ready', tries } });
  });
  // A try of a tenth of a second of silence, as the PC would hand it over.
  const silence = Buffer.alloc(44 + 3200);
  silence.write('RIFF', 0);
  silence.writeUInt32LE(36 + 3200, 4);
  silence.write('WAVEfmt ', 8);
  for (const [value, at] of [[16, 16], [16000, 24], [32000, 28]]) silence.writeUInt32LE(value, at);
  for (const [value, at] of [[1, 20], [1, 22], [2, 32], [16, 34]]) silence.writeUInt16LE(value, at);
  silence.write('data', 36);
  silence.writeUInt32LE(3200, 40);
  await desk.route('**/api/voice/check/*.wav', (route) => route.fulfill({ body: silence, contentType: 'audio/wav' }));
  ok('it can when the program listens', await until(async () => (
    !(await desk.locator('#voice-check-start').isDisabled()) && await desk.locator('#voice-check-off').isHidden()
  )));
  await desk.click('#voice-check-start');
  ok('the check names the key to hold, and the PC is told whose command it is', await until(async () => (
    (await desk.locator('#voice-check-how').textContent()).includes('Правый Ctrl')
    && checkedOnPc?.panel === 'game' && checkedOnPc?.button === voiced().id
  )), JSON.stringify(checkedOnPc));
  tries.push(
    { id: 1, text: 'карта', alone: 'карта', button: ['game', voiced().id], loudness: 0.4 },
    { id: 2, text: '', alone: 'парта', button: null, loudness: 0.01 },
    { id: 3, text: 'связь', alone: 'связь', button: ['game', fileOfGame().buttons[1].id], loudness: 0.3 },
  );
  const triesShown = () => desk.locator('#voice-check-list li').allTextContents();
  ok('every try is shown with what it was heard as', await until(async () => (await triesShown()).length === 3),
    (await triesShown()).join(' | '));
  const shown = await triesShown();
  ok('a try that was this command, one that was none, and one that was another button',
    shown[0].startsWith('эта кнопка') && shown[1].startsWith('не команда') && shown[2].startsWith('другая кнопка: Связь'),
    shown.join(' | '));
  ok('what the words sound like without the commands, and a try that was hardly said',
    shown[1].includes('слышится «парта»') && shown[1].includes('очень тихо') && !shown[0].includes('очень тихо'));
  ok('and how many were heard right', (await desk.locator('#voice-check-count').textContent()) === 'Услышано верно: 1 из 3');
  const played = desk.waitForRequest('**/api/voice/check/2.wav');
  await desk.locator('#voice-check-list li').nth(1).getByText('Прослушать').click();
  ok('a try can be played', Boolean(await played));
  const offers = () => desk.locator('#voice-check-list li button', { hasText: 'Добавить' }).allTextContents();
  ok('what a try sounded like can be added to the command, unless it was heard right',
    (await offers()).join('|') === 'Добавить «парта» в команду|Добавить «связь» в команду', (await offers()).join('|'));
  await desk.locator('#voice-check-list li').nth(1).getByText('Добавить').click();
  ok('added, it is one more way to say the command, saved like one that was typed', await until(async () => (
    voiced().voice === 'карта 2;парта' && (await desk.locator('#voice-command').inputValue()) === 'карта 2;парта'
  )), voiced().voice);
  tries.push({ id: 4, text: 'карта два', alone: 'парта', button: null, loudness: 0.3 });
  ok('and is not offered again', await until(async () => (
    (await triesShown()).length === 4 && (await offers()).join('|') === 'Добавить «связь» в команду'
  )), (await offers()).join('|'));
  // A toggle has three commands: a way to say it goes into the one that was meant.
  await desk.locator('#button-type [data-type="toggle"]').click();
  ok('of a toggle a try can be added to any of its three commands', await until(async () => (
    (await offers()).join('|') === 'Добавить «связь» в команду|Добавить «связь» в «включить»|Добавить «связь» в «выключить»'
  )), (await offers()).join('|'));
  await desk.locator('#voice-check-list li').nth(2).getByText('в «выключить»').click();
  ok('and is saved in that one alone', await until(() => (
    voiced().voice_off === 'закрыть карту;связь' && voiced().voice === 'карта 2;парта' && voiced().voice_on === 'открыть карту'
  )), JSON.stringify(voiced()));
  ok('after which no try offers it for another command', await until(async () => (await offers()).length === 0),
    (await offers()).join('|'));
  tries.push({
    id: 5, text: 'открыть карту', alone: 'открыть карту', button: ['game', voiced().id], loudness: 0.3,
    phrase: 'открыть карту', does: 'on',
  });
  ok('a try heard as the toggle says which of its commands it was', await until(async () => (
    (await triesShown())[4]?.includes('услышано «открыть карту»: включает')
  )), (await triesShown()).join(' | '));
  await desk.fill('#voice-turn-on', '[открыть карту');
  ok('a command of a toggle that is written wrong is named', await until(async () => (
    (await desk.locator('#voice-error').textContent()).startsWith('Команда «включить»: Скобка')
  )), await desk.locator('#voice-error').textContent());
  await desk.fill('#voice-turn-on', 'карта 2');
  ok('the editor warns of a phrase that switches the toggle and turns it one way', await until(async () => (
    (await desk.locator('#voice-advice').textContent()).includes('Фраза «карта 2» стоит и в команде')
  )), await desk.locator('#voice-advice').textContent());
  await desk.fill('#voice-turn-on', 'открыть карту');
  await until(async () => !(await desk.locator('#voice-advice').textContent()).includes('Фраза «карта 2»'));
  await shot(desk, 'pc-editor-voice-check', { fullPage: true });
  await desk.locator('#button-type [data-type="tap"]').click();
  await until(() => !('voice_off' in voiced()));
  await desk.locator('#button-list li').nth(1).click();
  ok('another button chosen, the check ends and the PC is told', await until(async () => (
    checkedOnPc === null && await desk.locator('#voice-check-box').isHidden()
  )));
  await desk.locator('#button-list li').first().click();
  // The PC ends a check by itself when the page was not seen for a while, or
  // nothing was said for long: then commands press keys again.
  await desk.click('#voice-check-start');
  ok('a check that was begun anew is shown', await until(async () => (
    checkedOnPc !== null && await desk.locator('#voice-check-box').isVisible()
  )));
  checkedOnPc = null;
  ok('a check the PC ended itself is ended on the page too', await until(async () => (
    (await desk.locator('#voice-check-box').isHidden()) && await desk.locator('#voice-check-start').isVisible()
  )));
  // Let a status poll already inside route.fetch() finish its reply first.
  await desk.unrouteAll({ behavior: 'wait' });
  await until(async () => desk.locator('#voice-check-start').isDisabled());

  await desk.fill('#voice-command', '');
  await desk.fill('#voice-reply', '');
  ok('a button whose voice is taken away is saved without it', await until(() => (
    !('voice' in voiced()) && !('reply' in voiced()) && !('reply_off' in voiced())
  )));
  ok('and nothing is said against it then', await until(async () => (await desk.locator('#voice-advice li').count()) === 0));
  await shot(desk, 'pc-editor-voice', { fullPage: true });

  // ---- the voice is turned on ------------------------------------------------
  // The program hears commands only when it is told to, and with a model that
  // is fetched apart. In test mode nothing is fetched: the page says why.
  const chosenOnPc = () => JSON.parse(fs.readFileSync(path.join(dataDir, 'settings.json'), 'utf8'));
  ok('the voice is off until it is turned on', !(await desk.locator('#voice-on').isChecked())
    && await desk.locator('#voice-body').isHidden());
  await desk.check('#voice-on');
  ok('turned on, it is saved on the PC', await until(() => chosenOnPc().voice === true));
  ok('and the page says that the model is not here', await until(async () => (
    (await desk.locator('#voice-state').textContent()) === 'Модели пока нет.'
  )));
  const modelText = () => desk.locator('#voice-model-text').textContent();
  ok('with its size and where it comes from', (await modelText()).includes('44 МБ')
    && (await modelText()).includes('alphacephei.com'), await modelText());
  await desk.click('#voice-fetch');
  ok('a model that did not come is said so, with the reason',
    await until(async () => (await modelText()).includes('не скачалась')), await modelText());
  ok('the key to hold is the right Ctrl at first, of eight to choose of',
    (await desk.locator('#voice-key').inputValue()) === 'rctrl'
    && (await desk.locator('#voice-key option').count()) === 8
    && (await desk.locator('#voice-key option:checked').textContent()) === 'Правый Ctrl');
  await desk.selectOption('#voice-key', 'caps');
  ok('another key is saved', await until(() => chosenOnPc().voice_key === 'caps'));
  ok('the microphone is the one of Windows until another is chosen',
    (await desk.locator('#voice-microphone option').first().textContent()) === 'Как в Windows'
    && (await desk.locator('#voice-microphone').inputValue()) === '');
  ok('the program answers with the phrase of the button until told otherwise',
    (await desk.locator('#voice-answer option:checked').textContent()) === 'Говорит фразу кнопки');
  await desk.selectOption('#voice-answer', 'sound');
  ok('another answer is saved', await until(() => chosenOnPc().voice_reply === 'sound'));
  ok('the answer sounds where Windows plays sound until another device is chosen',
    (await desk.locator('#voice-speaker option').first().textContent()) === 'Как в Windows'
    && (await desk.locator('#voice-speaker').inputValue()) === '');
  await shot(desk, 'pc-editor-voice-on', { fullPage: true });
  await desk.uncheck('#voice-on');
  ok('turned off, its choices are hidden again', await until(async () => (
    chosenOnPc().voice === false && await desk.locator('#voice-body').isHidden()
  )));

  // ---- one language for all devices -----------------------------------------
  // A device that is chosen and turned off stays in its list, said so.
  await desk.evaluate(() => fetch('/api/settings', {
    method: 'PUT',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ voice_speaker: 'Гарнитура, которой нет' }),
  }));
  await desk.selectOption('#language', 'en');
  ok('the editor switches language', await until(async () => (await desk.locator('#games h2').textContent()) === 'Games'));
  ok('the lists of the voice follow the language, and keep a device that is turned off',
    await until(async () => (
      (await desk.locator('#voice-microphone option').first().textContent()) === 'As in Windows'
      && (await desk.locator('#voice-speaker option:checked').textContent()) === 'Гарнитура, которой нет — not connected now'
    )), await desk.locator('#voice-speaker option:checked').textContent());
  await desk.evaluate(() => fetch('/api/settings', {
    method: 'PUT',
    headers: { 'content-type': 'application/json' },
    body: JSON.stringify({ voice_speaker: '' }),
  }));
  ok('the phone follows the language chosen on the PC', await until(async () => (await page.locator('#status-text').textContent()) === 'Connected'));
  ok('names typed by the user are not translated', (await page.locator('.btn .label').allTextContents()).join() === 'Карта,Связь');
  await desk.selectOption('#language', 'auto');
  ok('"auto" gives the language back to the browser', await until(async () => (await page.locator('#status-text').textContent()) === 'На связи'));
  await until(async () => (await desk.locator('#games h2').textContent()) === 'Игры');

  // ---- a newer version of the program ----------------------------------------
  // Test mode asks nothing outside the PC, so the answer of the PC is changed on its way.
  ok('no notice while no newer version is known', await desk.locator('#update').isHidden());
  const settingsFile = () => JSON.parse(fs.readFileSync(path.join(dataDir, 'settings.json'), 'utf8'));
  ok('the footer has a link to the licences of what the program is made of',
    (await desk.locator('footer a[href="/licences.txt"]').textContent()) === 'Лицензии'
    && (await (await fetch(`${editor}/licences.txt`)).text()).includes('MIT License'));
  ok('the check for a new version is on by default', await desk.locator('#check-updates').isChecked());
  await desk.route('**/api/status', async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...(await response.json()), update: '9.9.9' } });
  });
  ok('the editor tells that a newer version is out',
    await until(async () => (await desk.locator('#update-text').textContent()) === 'Вышел Game Remote 9.9.9.'));
  ok('the notice links to the latest release',
    (await desk.locator('#update a').getAttribute('href')) === 'https://github.com/godsfear/game-remote/releases/latest'
    && (await desk.locator('#update a').textContent()) === 'Скачать');
  await shot(desk, 'pc-editor-update', { fullPage: true });
  await desk.unrouteAll({ behavior: 'wait' });
  ok('the notice goes away with the newer version', await until(() => desk.locator('#update').isHidden()));
  await desk.uncheck('#check-updates');
  ok('the switch of the check is saved on the PC', await until(() => settingsFile().check_updates === false));
  await desk.reload();
  await desk.waitForSelector('#game-list li');
  ok('the switch stays off after the page is opened again', !(await desk.locator('#check-updates').isChecked()));
  await desk.check('#check-updates');
  ok('the check is turned on again', await until(() => settingsFile().check_updates === true));
  // The PC does not answer: the box must not show a choice that was not saved.
  const noted = errors.length;
  await desk.route(/\/api\/(settings|status)$/, (route) => route.abort());
  await desk.click('#check-updates');
  ok('a switch the PC could not save goes back and the editor says so', await until(async () => (
    (await desk.locator('#check-updates').isChecked()) && (await desk.locator('#save-state.error').count()) === 1
  )) && settingsFile().check_updates === true);
  await desk.unroute(/\/api\/(settings|status)$/);
  // The start with Windows: in test mode the box changes nothing in Windows.
  ok('the editor offers to start the program with Windows, and it is off at first',
    (await desk.locator('#autostart-field').isVisible()) && !(await desk.locator('#autostart').isChecked()));
  await desk.check('#autostart');
  ok('the box of the start with Windows reaches the PC', await until(async () => (await status()).autostart === true));
  ok('and is not written into the file of settings', !('autostart' in settingsFile()));
  await desk.uncheck('#autostart');
  ok('and it is taken back', await until(async () => (await status()).autostart === false));
  // Another window of the editor changes the setting: this one follows.
  await desk.evaluate(() => fetch('/api/settings', {
    method: 'PUT', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ check_updates: false }),
  }));
  ok('the switch follows a change made in another window',
    await until(async () => !(await desk.locator('#check-updates').isChecked())));
  // The browser noted the requests cut off above in its console: those are expected.
  // Dropped here, after a poll that went through, so that none of them comes late.
  errors.push(...errors.splice(noted).filter((line) => !line.includes('net::ERR_FAILED')));
  await desk.check('#check-updates');
  ok('and is turned on from this one', await until(() => settingsFile().check_updates === true));

  // A file edited by hand shows up in the open editor.
  const demoFile = path.join(dataDir, 'panels', 'demo', 'panel.json');
  const demo = JSON.parse(fs.readFileSync(demoFile, 'utf8'));
  fs.writeFileSync(demoFile, JSON.stringify({ ...demo, name: 'Демо из файла' }));
  ok('the editor notices a file edited by hand', await until(async () => (
    (await desk.locator('#game-list').textContent()).includes('Демо из файла')
  )));

  await desk.click('#delete-game');
  ok('a deleted game leaves the phone', await until(async () => (await page.locator('#panel-name.many').count()) === 0));
  ok('a deleted game is kept in the trash folder', fs.readdirSync(path.join(dataDir, 'trash')).length === 1);
  await shot(desk, 'pc-page', { fullPage: true });

  // ---- wrong or missing key -------------------------------------------------
  const stranger = await browser.newContext({ ...phoneOptions, locale: 'en-US' });
  const wrong = await stranger.newPage();
  await wrong.goto(`${remote}/#pair=not-the-code`);
  await wrong.waitForSelector('#message:not([hidden])');
  ok('a wrong code asks to scan again', (await wrong.locator('#message').textContent()).includes('Scan the code'));
  ok('a wrong code shows no buttons', (await wrong.locator('.btn').count()) === 0);
  await wrong.evaluate(() => localStorage.setItem('gameRemote.deviceKey', 'made-up-key'));
  await wrong.reload();
  await wrong.waitForSelector('#message:not([hidden])');
  ok('an unknown key is refused', (await wrong.locator('#message').textContent()).includes('disconnected'));
  ok('nobody was added to the list', (await status()).devices.length === 1);
  const bare = await stranger.newPage();
  await bare.goto(remote);
  await bare.waitForSelector('#message:not([hidden])');
  ok('no key asks to scan', (await bare.locator('#message').textContent()).includes('Scan the QR code'));
  await shot(bare, 'phone-no-key');

  ok('no errors in the browser console', errors.length === 0, errors.join(' | '));

  // ---- sets: a game as a file to share ---------------------------------------
  // After the console check: the refused file below is an error there by design.
  const games = async () => (await (await fetch(`${editor}/api/panels`)).json()).panels;
  // Whoever goes to a text field while a shortcut is recorded means to type there.
  const keysBefore = (await games())[0].buttons[0].keys;
  await desk.locator('#button-list li').first().click();
  const labelBefore = await desk.locator('#button-label').inputValue();
  await desk.click('#record');
  await desk.click('#button-label');
  await desk.keyboard.press('End');
  await desk.keyboard.type('x');
  ok('typing into a text field ends the recording of a shortcut',
    (await desk.locator('#button-label').inputValue()) === `${labelBefore}x`
    && (await desk.locator('#combo.recording').count()) === 0);
  await desk.fill('#button-label', labelBefore);
  await saved();
  ok('and the keys typed there are not the shortcut of the button',
    (await games())[0].buttons[0].keys === keysBefore);
  // The same when the export asks its question.
  await desk.click('#record');
  await desk.click('#export-set');
  ok('the export asks for the language of the labels and offers the one of the page',
    /^(ru|en)$/.test(await desk.locator('#export-language').inputValue()));
  await desk.fill('#export-language', '12');
  await desk.click('#export-ok');
  ok('an answer that is not two letters is not taken', await desk.locator('#export-dialog').evaluate((dialog) => dialog.open));
  await desk.locator('#export-language').selectText();
  await desk.keyboard.type('ru');
  ok('the answer is typed into the question, not into the recording of a shortcut',
    (await desk.locator('#export-language').inputValue()) === 'ru');
  const [download] = await Promise.all([desk.waitForEvent('download'), desk.click('#export-ok')]);
  ok('and the button keeps its shortcut', (await games())[0].buttons[0].keys === keysBefore);
  const [original0] = await games();
  ok('a game is exported as a zip named after its folder', download.suggestedFilename() === 'demo.zip');
  const [setChooser] = await Promise.all([desk.waitForEvent('filechooser'), desk.click('#import-set')]);
  await setChooser.setFiles(await download.path());
  await desk.waitForSelector('#same-dialog[open]');
  ok('a set called like a game of the PC changes nothing until the user says what to do',
    (await games()).length === 1 && (await desk.locator('#same-text').textContent()).includes(original0.name));
  await desk.click('#same-add');
  ok('an imported set becomes a new game', await until(async () => (await games()).length === 2));
  const [original, copy] = await games();
  ok('with the same name and buttons', copy.name === original.name
    && JSON.stringify(copy.buttons) === JSON.stringify(original.buttons));
  ok('the editor opens the imported game', await until(async () => (
    (await desk.locator('#game-list button[aria-current="true"]').getAttribute('data-panel')) === copy.id
  )));
  const phonePanel = () => page.evaluate(() => localStorage.getItem('gameRemote.panel'));
  ok('an alternative starts in the editor only', await desk.locator('#activate-set').isVisible()
    && await phonePanel() === original.id && await page.locator('#panel-name.many').count() === 0);
  await shot(desk, 'pc-alternative');
  await desk.click('#activate-set');
  ok('the phone and editor switch together', await until(async () => (
    await phonePanel() === copy.id && await desk.locator('#activate-set').isHidden()
    && await desk.locator(`[data-panel="${copy.id}"] .set-state.active`).count() === 1
  )));
  await desk.click(`#game-list button[data-panel="${original.id}"]`);
  ok('selecting a game to edit does not activate it', await phonePanel() === copy.id);
  await desk.click('#activate-set');
  ok('the original can be brought back without reinstalling', await until(async () => (
    await phonePanel() === original.id && await desk.locator('#activate-set').isHidden()
  )));
  const [badChooser] = await Promise.all([desk.waitForEvent('filechooser'), desk.click('#import-set')]);
  await badChooser.setFiles({ name: 'notes.zip', mimeType: 'application/zip', buffer: Buffer.from('not a zip') });
  ok('a file that is not a set is refused with a reason', await until(async () => (
    (await desk.locator('#save-state.error').textContent()).includes('zip')
  )));
  ok('and the refusal does not read as a failed save',
    !/Not saved|Не сохранено/.test(await desk.locator('#save-state').textContent()));
  // What the PC answers to a set of a newer version; the page says it in its language.
  await desk.route('**/api/sets*', (route) => route.fulfill({
    status: 422, contentType: 'application/json', body: '{"error":"newer_version"}',
  }), { times: 1 });
  const [newerChooser] = await Promise.all([desk.waitForEvent('filechooser'), desk.click('#import-set')]);
  await newerChooser.setFiles(await download.path());
  ok('a set made for a newer version asks to update the program', await until(async () => (
    /Обновите программу|Update the program/.test(await desk.locator('#save-state').textContent())
  )));
  // What the PC answers to a set with macros: the page asks before it goes on.
  await desk.route('**/api/sets*', (route) => route.fulfill({
    status: 409, contentType: 'application/json', body: '{"error":"macros","count":3,"window":"X4.exe"}',
  }), { times: 1 });
  const [macroChooser] = await Promise.all([desk.waitForEvent('filechooser'), desk.click('#import-set')]);
  await macroChooser.setFiles(await download.path());
  await desk.waitForSelector('#macros-dialog[open]');
  const asked = await desk.locator('#macros-text').textContent();
  ok('a set with macros is asked about, with their number and the window they press keys in',
    asked.includes('3') && asked.includes('X4.exe'));
  const gamesBefore = (await games()).length;
  await desk.click('#macros-dialog button[value="cancel"]');
  await sleep(300);
  ok('and a set that is not welcome changes nothing', (await games()).length === gamesBefore);

  // A game that cannot be saved keeps what the page has when another game arrives.
  await desk.click(`#game-list button[data-panel="${original.id}"]`);
  const columnsShown = Number(await desk.locator('#columns').textContent());
  await desk.fill('#game-name', '');
  await desk.click('#columns-more');
  const [thirdChooser] = await Promise.all([desk.waitForEvent('filechooser'), desk.click('#import-set')]);
  await thirdChooser.setFiles(await download.path());
  await desk.waitForSelector('#same-dialog[open]');
  await desk.click('#same-add');
  await until(async () => (await games()).length === 3);
  ok('the save that failed is still reported after the import',
    await until(() => desk.locator('#save-state.error').count()));
  await desk.click(`#game-list button[data-panel="${original.id}"]`);
  ok('a game that could not be saved keeps its edits when a set is imported',
    Number(await desk.locator('#columns').textContent()) === columnsShown + 1
    && (await desk.locator('#game-name').inputValue()) === '');
  await desk.fill('#game-name', original.name);
  await saved();

  // "Replace": the set takes the place of the game, which goes to the trash folder.
  const trashBefore = fs.readdirSync(path.join(dataDir, 'trash')).length;
  // A second tab changes the active set after the dialog has named the first one.
  const activateElsewhere = (id) => desk.evaluate(async (panel) => {
    const { panel_versions: versions } = await (await fetch('/api/panels')).json();
    return (await fetch(`/api/panels/${panel}/activate`, {
      method: 'POST', headers: { 'If-Match': `"${versions[panel]}"` },
    })).ok;
  }, id);
  const [staleChooser] = await Promise.all([desk.waitForEvent('filechooser'), desk.click('#import-set')]);
  await staleChooser.setFiles(await download.path());
  await desk.waitForSelector('#same-dialog[open]');
  ok('the replacement dialog identifies the current set',
    (await desk.locator('#same-text').textContent()).includes(original.id));
  ok('another tab can switch the set before confirmation', await activateElsewhere(copy.id));
  await desk.click('#same-replace');
  ok('stale confirmation leaves both sets intact and asks to import again',
    await until(async () => /import again|импорт заново/i.test(await desk.locator('#save-state').textContent()))
    && fs.readdirSync(path.join(dataDir, 'trash')).length === trashBefore);
  await activateElsewhere(original.id);
  await desk.click('#columns-more');
  await saved();
  const [fourthChooser] = await Promise.all([desk.waitForEvent('filechooser'), desk.click('#import-set')]);
  await fourthChooser.setFiles(await download.path());
  await desk.waitForSelector('#same-dialog[open]');
  await desk.click('#same-replace');
  ok('a replaced game is what the set says', await until(async () => (
    (await games()).find((game) => game.id === original.id).columns === original.columns
  )));
  ok('it keeps its place, and the old one is in the trash folder', (await games()).length === 3
    && fs.readdirSync(path.join(dataDir, 'trash')).length === trashBefore + 1);
  ok('the editor shows the game that was replaced', await until(async () => (
    (await desk.locator('#game-list button[aria-current="true"]').getAttribute('data-panel')) === original.id
    && Number(await desk.locator('#columns').textContent()) === original.columns
  )));

  // An export waits for a save that is on its way.
  const order = [];
  const noteExport = () => order.push('export'); // the download begins
  const noteSave = (response) => { if (response.request().method() === 'PUT') order.push('saved'); };
  desk.on('download', noteExport);
  desk.on('response', noteSave);
  await desk.route(`**/api/panels/${original.id}`, async (route) => {
    if (route.request().method() === 'PUT') await new Promise((resolve) => { setTimeout(resolve, 700); });
    await route.continue().catch(() => {}); // the route may be gone when the check fails
  });
  await desk.click('#columns-less');
  await desk.waitForTimeout(600); // the save was sent and is held by the route above
  await desk.click('#export-set');
  await Promise.all([desk.waitForEvent('download'), desk.click('#export-ok')]);
  ok('an export waits for the save that is on its way', order.join() === 'saved,export', order.join());
  await desk.unroute(`**/api/panels/${original.id}`);
  desk.off('download', noteExport);
  desk.off('response', noteSave);

  // ---- the catalogue of sets -------------------------------------------------
  // In test mode the catalogue is a folder of the data: nothing is asked of GitHub.
  await desk.click('#open-catalogue');
  await desk.waitForSelector('#catalogue-dialog[open]');
  ok('without a catalogue the window says that test mode has none, and where the sets are',
    await until(async () => (
      (await desk.locator('#catalogue-state').textContent()).startsWith('В тестовом режиме')
      && await desk.locator('#catalogue-page a').isVisible()
      && (await desk.locator('#catalogue-list li').count()) === 0
    )));
  await desk.click('#catalogue-close');
  const buildSets = path.join(__dirname, '..', '..', 'tools', 'build_sets.py');
  execFileSync(python, [buildSets, path.join(dataDir, 'catalogue')]);
  const gamesBeforeCatalogue = (await games()).length;
  await desk.click('#open-catalogue');
  await desk.waitForSelector('#catalogue-list li');
  const x4 = desk.locator('#catalogue-list li[data-set="x4-foundations"]');
  ok('the catalogue shows its sets with their covers and descriptions',
    (await desk.locator('#catalogue-list li').count()) === 2
    && (await x4.locator('strong').textContent()) === 'X4: Foundations'
    && (await x4.textContent()).includes('«Карта сектора» работает при открытой карте')
    && (await x4.textContent()).includes('EN, RU · кнопок: 18')
    && await x4.locator('img.cover').evaluate((img) => img.complete && img.naturalWidth > 0));
  ok('a list that came says nothing else',
    await desk.locator('#catalogue-state').isHidden() && await desk.locator('#catalogue-page').isHidden());
  await shot(desk, 'pc-catalogue');
  // Two clicks in a row: the second finds the button off, and one game is made.
  await x4.locator('button').dblclick();
  ok('a set of the catalogue becomes a game, and the window closes', await until(async () => (
    (await games()).length === gamesBeforeCatalogue + 1
    && await desk.locator('#catalogue-dialog').evaluate((dialog) => !dialog.open)
    && (await desk.locator('#game-name').inputValue()) === 'X4: Foundations'
  )));
  await sleep(500);
  ok('a second click on the button does not install the set once more',
    (await games()).length === gamesBeforeCatalogue + 1
    && await desk.locator('#same-dialog').evaluate((dialog) => !dialog.open));
  ok('its description came with it',
    (await desk.locator('#game-about').inputValue()).startsWith('Полёт, меню и камера'));
  // The same questions as for a file.
  await desk.click('#open-catalogue');
  await desk.waitForSelector('#catalogue-list li');
  ok('a set whose game is here already says so',
    (await x4.textContent()).includes('Игра с таким названием уже есть'));
  await x4.locator('button').click();
  await desk.waitForSelector('#same-dialog[open]');
  await desk.click('#same-add');
  ok('and the answer installs it next to the game', await until(async () => (
    (await games()).length === gamesBeforeCatalogue + 2
    && await desk.locator('#catalogue-dialog').evaluate((dialog) => !dialog.open)
  )));
  // A zip that is not the one the list names is refused, and the window says why.
  await desk.click('#open-catalogue');
  await desk.waitForSelector('#catalogue-list li');
  fs.appendFileSync(path.join(dataDir, 'catalogue', 'x4-foundations.zip'), 'x');
  await x4.locator('button').click();
  ok('a set that is not what the list says is refused in the window', await until(async () => (
    (await desk.locator('#catalogue-state').textContent()).startsWith('Каталог сейчас обновляется')
  )) && (await games()).length === gamesBeforeCatalogue + 2
    && await x4.locator('button').isEnabled());
  ok('and the button that was pressed keeps the focus of the keyboard',
    await x4.locator('button').evaluate((button) => button === document.activeElement));
  await desk.click('#catalogue-close');
  // A set this program cannot read, and one with macros: said before anything is downloaded.
  const listFile = path.join(dataDir, 'catalogue', 'sets.json');
  const listed = JSON.parse(fs.readFileSync(listFile, 'utf8'));
  Object.assign(listed.sets.find((one) => one.name === 'x4-foundations'), { format: 99, needs: '9.0.0' });
  Object.assign(listed.sets.find((one) => one.name === 'star-citizen'), { macros: 2, window: 'StarCitizen.exe' });
  fs.writeFileSync(listFile, JSON.stringify(listed));
  await desk.click('#open-catalogue');
  await desk.waitForSelector('#catalogue-list li');
  ok('a set of a newer program names the version it needs and has no button',
    (await x4.textContent()).includes('Нужен Game Remote 9.0.0 или новее')
    && (await x4.locator('button').count()) === 0);
  const star = desk.locator('#catalogue-list li[data-set="star-citizen"]');
  ok('a set with macros says how many they are and in which window they press keys',
    (await star.textContent()).includes('Макросов: 2')
    && (await star.textContent()).includes('StarCitizen.exe')
    && (await star.locator('button').count()) === 1);
  await shot(desk, 'pc-catalogue-newer');
  await desk.click('#catalogue-close');

  for (const game of (await games()).filter((candidate) => candidate.id !== original.id)) {
    await desk.click(`#game-list button[data-panel="${game.id}"]`);
    await desk.click('#delete-game');
    await until(async () => !(await games()).some((candidate) => candidate.id === game.id));
  }

  // ---- a save that fails is tried again ------------------------------------
  // Comes after the console check: the refused request is an error there by design.
  const addGame = async (name) => {
    await desk.click('#add-game');
    await desk.waitForFunction(() => document.activeElement?.id === 'game-name');
    await desk.keyboard.type(name);
    await saved();
  };
  await addGame('First');
  await addGame('Second');
  await desk.route('**/api/panels/game', (route) => (
    route.request().method() === 'PUT' ? route.fulfill({ status: 500, body: '{}' }) : route.continue()
  ));
  await desk.click('#game-list button[data-panel="game"]');
  await desk.click('#columns-more');
  ok('a failed save is reported', await until(() => desk.locator('#save-state.error').count()));
  await desk.unroute('**/api/panels/game');
  await desk.click('#game-list button[data-panel="game-2"]');
  await desk.click('#columns-more');
  await saved();
  ok('a save that failed is tried again with the next one',
    (await stored('game')).columns === 4 && (await stored('game-2')).columns === 4);
  for (const id of ['game', 'game-2']) {
    await desk.click(`#game-list button[data-panel="${id}"]`);
    await desk.click('#delete-game');
    await until(async () => !(await stored(id)));
  }

  // A link with a damaged code still opens the page.
  const damaged = await stranger.newPage();
  await damaged.goto(`${remote}/#pair=%E0%A4%A`);
  await damaged.waitForSelector('#message:not([hidden])');
  ok('a damaged link asks to scan', (await damaged.locator('#message').textContent()).includes('Scan the QR code'));
  await damaged.close();

  // ---- the PC disappears while a key is held --------------------------------
  await touch('touchStart', [{ ...fwd, id: 1 }]);
  await until(async () => (await held()) === '["KeyW"]');
  killServer();
  ok('the phone shows the lost connection', await until(() => page.locator('#status.offline').count(), 8000));
  ok('the held button is no longer shown pressed', (await page.locator('.btn.down').count()) === 0);
  ok('a short break shows no explanation yet', await page.locator('#notice').isHidden());
  ok('a lasting break explains what to check', await until(() => page.locator('#notice').isVisible(), 8000));
  await shot(page, 'phone-offline');
  await touch('touchEnd', [{ ...fwd, id: 1 }]);
  await startServer(ports);
  ok('the phone reconnects by itself', await until(() => page.locator('#status.online').count(), 15000));
  ok('nothing is held after the reconnect', (await held()) === '[]');
  ok('the explanation goes away with the connection', await page.locator('#notice').isHidden());

  // ---- a rejected press, with a fake PC -------------------------------------
  const mock = await phone.newPage();
  await mock.addInitScript(() => {
    window.buzzes = [];
    Object.defineProperty(navigator, 'vibrate', { value: (pattern) => { window.buzzes.push(pattern); return true; } });
  });
  let fakePc = null; // the fake PC's end of the connection
  let activeAtWelcome; // what its "welcome" says about the active window; nothing at first
  const upsFromPhone = [];
  const downsFromPhone = [];
  const talksFromPhone = [];
  await mock.routeWebSocket(/\/ws$/, (ws) => {
    fakePc = ws;
    ws.onMessage((text) => {
      const message = JSON.parse(text);
      const reply = (data) => ws.send(JSON.stringify(data));
      if (message.type === 'hello') {
        reply({
          type: 'welcome',
          active: activeAtWelcome,
          panels: [{
            id: 'u',
            name: 'Undecember',
            columns: 2,
            buttons: [
              { id: 'a', label: 'Зелье', type: 'tap', color: '#c44f6a', image: null },
              { id: 'b', label: 'Навык', type: 'hold', color: null, image: null },
            ],
          }, {
            id: 'mock-x4',
            name: 'X4',
            columns: 2,
            buttons: [{ id: 'map', label: 'Карта', type: 'tap', color: null, image: null }],
          }],
        });
      }
      if (message.type === 'talk') talksFromPhone.push(message.on);
      if (message.type === 'up') upsFromPhone.push(message.button);
      if (message.type === 'down') downsFromPhone.push(message.button);
      if (message.type === 'ping') reply({ type: 'pong', t: message.t });
      if (message.type === 'down') reply({ type: 'ack', id: message.id, ok: false, reason: 'elevated' });
    });
  });
  await mock.goto(remote);
  await mock.waitForSelector('#status.online');
  await mock.locator('.btn[data-button="a"]').tap();
  await mock.waitForSelector('#toast:not([hidden])');
  ok('a rejected press says why', (await mock.locator('#toast').textContent()).includes('администратора'));
  ok('a rejected press feels different from an accepted one', (await mock.evaluate(() => JSON.stringify(window.buzzes))) === '[12,[30,60,30]]');
  await shot(mock, 'phone-rejected');
  // The PC ended a macro of this phone before its last step, and says why.
  await mock.waitForSelector('#toast', { state: 'hidden' });
  fakePc.send(JSON.stringify({ type: 'stopped', panel: 'u', button: 'b', reason: 'not_focused' }));
  ok('a macro the PC stopped says why', await until(async () => (
    (await mock.locator('#toast').isVisible()) && (await mock.locator('#toast').textContent()).includes('не активно')
  )));
  ok('and marks its button like a press that was refused',
    (await mock.locator('.btn.rejected[data-button="b"]').count()) === 1
    && (await mock.evaluate(() => JSON.stringify(window.buzzes))).endsWith(',[30,60,30],[30,60,30]]'));

  // ---- the "talk" button: held while a voice command is said -----------------
  ok('there is no "talk" button while the PC does not hear commands', await mock.locator('#talk').isHidden());
  const roomBefore = (await mock.locator('#grid').boundingBox()).height;
  fakePc.send(JSON.stringify({ type: 'voice', on: true }));
  ok('it comes when the PC begins to hear', await until(async () => (
    (await mock.locator('#talk').isVisible()) && (await mock.locator('#talk').textContent()).trim() === 'Держите и говорите'
  )));
  ok('and the buttons make room for it', (await mock.locator('#grid').boundingBox()).height < roomBefore
    && (await mock.evaluate(() => document.documentElement.scrollHeight <= window.innerHeight)));
  const talkBox = await mock.locator('#talk').boundingBox();
  const thumb = { x: talkBox.x + talkBox.width / 2, y: talkBox.y + talkBox.height / 2, id: 3 };
  const talkCdp = await phone.newCDPSession(mock);
  await talkCdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [thumb] });
  ok('held, it tells the PC so', await until(async () => (
    talksFromPhone.join() === 'true' && (await mock.locator('#talk.down').count()) === 1
  )));
  const toastBox = await mock.locator('#toast').boundingBox();
  ok('what the PC refused is told above the button, not over it',
    !toastBox || toastBox.y + toastBox.height <= talkBox.y, JSON.stringify([toastBox, talkBox]));
  await shot(mock, 'phone-talk');
  await talkCdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
  ok('let go, it tells that too', await until(async () => (
    talksFromPhone.join() === 'true,false' && (await mock.locator('#talk.down').count()) === 0
  )));
  await talkCdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [thumb] });
  await until(() => talksFromPhone.length === 3);
  // Other news from the PC comes while the finger is down: the PC goes on
  // hearing, so the button stays held, and the PC is told when it is let go.
  fakePc.send(JSON.stringify({ type: 'released' }));
  fakePc.send(JSON.stringify({ type: 'lit', panel: 'u', button: 'b', on: false }));
  await mock.waitForTimeout(100);
  ok('news from the PC does not let go of it', (await mock.locator('#talk.down').count()) === 1
    && talksFromPhone.length === 3);
  await talkCdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
  ok('and the PC is told when the finger is lifted', await until(() => talksFromPhone.join() === 'true,false,true,false'));
  await mock.waitForSelector('#toast', { state: 'hidden' });
  fakePc.send(JSON.stringify({ type: 'unheard', reason: 'not_focused' }));
  ok('what was said for nothing is told on the phone, with the reason', await until(async () => (
    (await mock.locator('#toast').isVisible()) && (await mock.locator('#toast').textContent()).includes('Окно игры не активно')
  )));
  await talkCdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [thumb] });
  await until(() => talksFromPhone.length === 5);
  fakePc.send(JSON.stringify({ type: 'voice', on: false }));
  ok('it goes when the PC hears no more, even under a finger', await until(async () => (
    (await mock.locator('#talk').isHidden()) && talksFromPhone.join() === 'true,false,true,false,true,false'
  )));
  await talkCdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
  await talkCdp.detach();

  // ---- the phone follows the game whose window is active on the PC ----------
  const shownGame = () => mock.locator('#panel-name').textContent();
  const active = (...ids) => fakePc.send(JSON.stringify({ type: 'active', panels: ids }));
  const choose = async (name) => {
    await mock.locator('#panel-name').click();
    await mock.locator('#panel-items button', { hasText: name }).click();
  };
  const skill = await mock.locator('.btn[data-button="b"]').boundingBox();
  const finger = { x: skill.x + skill.width / 2, y: skill.y + skill.height / 2, id: 1 };
  const mockCdp = await phone.newCDPSession(mock);
  await mockCdp.send('Input.dispatchTouchEvent', { type: 'touchStart', touchPoints: [finger] });
  await mock.waitForSelector('.btn.down');
  // The buttons change under the finger: what it was about to press must not be
  // pressed. The page itself touches the new button the moment it appears, so
  // the check does not depend on how fast this script is.
  await mock.evaluate(() => {
    const name = document.getElementById('panel-name');
    new MutationObserver((changes, observer) => {
      if (name.textContent !== 'X4') return;
      observer.disconnect();
      const map = document.querySelector('.btn[data-button="map"]');
      for (const type of ['pointerdown', 'pointerup']) {
        map.dispatchEvent(new PointerEvent(type, { pointerId: 7, bubbles: true }));
      }
      window.touchedAtOnce = true;
    }).observe(name, { childList: true, characterData: true, subtree: true });
  });
  active('mock-x4');
  await mock.waitForFunction(() => window.touchedAtOnce);
  await mockCdp.send('Input.dispatchTouchEvent', { type: 'touchEnd', touchPoints: [] });
  ok('the phone opens the game whose window became active', (await shownGame()) === 'X4');
  ok('and lets go of what was held in the other game', await until(() => upsFromPhone.includes('b')));
  ok('and says so with a pulse of its own',
    (await mock.evaluate(() => JSON.stringify(window.buzzes))).endsWith(',[12,40,12,40,12]]'));
  await mock.waitForTimeout(600);
  ok('a touch right after the change presses nothing', !downsFromPhone.includes('map'));
  await mock.locator('.btn[data-button="map"]').tap();
  ok('a moment later the buttons work', await until(() => downsFromPhone.includes('map')));
  await choose('Undecember');
  active('mock-x4'); // what a reconnect in the middle of the game says again
  await mock.waitForTimeout(300);
  ok('the same news twice leaves the game the player chose', (await shownGame()) === 'Undecember');
  active();
  active('mock-x4');
  ok('coming back to the window of the game opens it again', await until(async () => (await shownGame()) === 'X4'));
  active();
  active('mock-x4', 'u');
  await mock.waitForTimeout(300);
  ok('a game that is bound to the active window too stays open', (await shownGame()) === 'X4');

  // The phone is taken in hand when the game is running already: "welcome" says so.
  await choose('Undecember');
  activeAtWelcome = null; // the PC cannot tell at this moment
  await mock.reload();
  await mock.waitForSelector('#status.online');
  ok('a PC that does not know the active window leaves the game that was open',
    await until(async () => (await shownGame()) === 'Undecember'));
  activeAtWelcome = ['mock-x4'];
  await mock.reload();
  await mock.waitForSelector('#status.online');
  ok('a phone that connects in the middle of a game opens it', await until(async () => (await shownGame()) === 'X4'));

  await browser.close();
}

main()
  .catch((error) => {
    console.error(error);
    failed += 1;
  })
  .finally(async () => {
    killServer();
    await removeFolder(dataDir);
    console.log(failed ? `${failed} FAILED` : 'ALL OK');
    process.exit(failed ? 1 : 0);
  });
